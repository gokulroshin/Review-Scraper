import os
import re
import json
import logging
from typing import Optional, Dict, Any
from tenacity import retry, stop_after_attempt, wait_exponential

import groq

from config import load_config

logger = logging.getLogger("processing.llm_client")


class GroqClient:
    """Wrapper around the official Groq SDK providing robust chat and JSON completion methods."""

    def __init__(self, api_key: Optional[str] = None, model: Optional[str] = None):
        cfg = load_config()
        self.api_key = api_key or cfg.groq_api_key
        self.model = model or cfg.groq_model
        self._client: Optional[groq.Groq] = None

    def is_available(self) -> bool:
        """Check if Groq API key is present."""
        return bool(self.api_key and self.api_key.strip())

    def _get_client(self) -> groq.Groq:
        """Lazy initialization of Groq client."""
        if not self.is_available():
            raise ValueError("Groq API key is missing. Set GROQ_API_KEY in environment or .env.")
        if self._client is None:
            self._client = groq.Groq(api_key=self.api_key)
        return self._client

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, max=10),
        reraise=True
    )
    def chat(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.3,
        max_tokens: int = 4096
    ) -> str:
        """Execute a text chat completion request with retry handling."""
        client = self._get_client()
        logger.debug("Sending Groq chat request using model '%s'", self.model)
        
        response = client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            temperature=temperature,
            max_tokens=max_tokens
        )
        return response.choices[0].message.content or ""

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, max=10),
        reraise=True
    )
    def chat_json(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.3
    ) -> Dict[str, Any]:
        """
        Execute a chat completion expecting structured JSON response.
        Enforces JSON mode and applies robust fallback parsing.
        """
        client = self._get_client()
        logger.debug("Sending Groq chat_json request using model '%s'", self.model)

        response = client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            response_format={"type": "json_object"},
            temperature=temperature,
            max_tokens=4096
        )
        raw_text = response.choices[0].message.content or ""
        return self._clean_and_parse_json(raw_text)

    def _clean_and_parse_json(self, raw_text: str) -> Dict[str, Any]:
        """Clean markdown code fences and parse JSON string into dict."""
        if not raw_text or not raw_text.strip():
            return {}

        text = raw_text.strip()
        # Remove ```json ... ``` markdown wrappers if present
        text = re.sub(r'^```(?:json)?\s*', '', text, flags=re.IGNORECASE)
        text = re.sub(r'\s*```$', '', text)

        try:
            return json.loads(text)
        except json.JSONDecodeError:
            # Fallback regex search for JSON object {...}
            match = re.search(r'\{.*\}', text, re.DOTALL)
            if match:
                try:
                    return json.loads(match.group(0))
                except json.JSONDecodeError:
                    pass
            logger.error("Failed to parse JSON output from Groq LLM response: %s", raw_text)
            raise ValueError(f"Invalid JSON returned from Groq API: {raw_text[:200]}")
