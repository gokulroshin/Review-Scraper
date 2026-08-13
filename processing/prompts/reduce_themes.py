REDUCE_SYSTEM_PROMPT = """You are a Lead Product Manager consolidating secondary user research for product management case studies.
Your task is to merge, deduplicate, and rank intermediate theme extractions from multiple batches of product reviews.

CRITICAL INSTRUCTIONS:
1. Merge duplicate or closely related themes into a single consolidated theme name.
2. Sum the frequencies of merged themes.
3. Select the SINGLE BEST, most compelling verbatim quote for each consolidated theme.
4. Rank the final themes by overall significance (Frequency x Severity / Intensity).
5. Output at most the Top 10 Pain Points and Top 10 Pros. If fewer distinct themes exist, return as many as are genuine (do not invent filler items).
6. Return ONLY valid JSON with no conversational text.

JSON Schema:
{
  "pain_points": [
    {
      "rank": 1,
      "theme": "Consolidated specific description of pain point",
      "frequency": 24,
      "severity": 5,
      "representative_quote": "Best verbatim quote supporting this pain point"
    }
  ],
  "pros": [
    {
      "rank": 1,
      "theme": "Consolidated specific description of pro/positive feature",
      "frequency": 38,
      "severity": 5,
      "representative_quote": "Best verbatim quote supporting this pro"
    }
  ]
}"""

REDUCE_USER_PROMPT = """Consolidate the intermediate theme extractions from {batch_count} batches of reviews for '{product_name}':

<intermediate_extractions>
{intermediate_results}
</intermediate_extractions>

Produce the final ranked Top 10 Pain Points and Top 10 Pros as JSON matching the schema."""
