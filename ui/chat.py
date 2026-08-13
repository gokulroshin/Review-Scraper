import streamlit as st
from typing import List

from models import ProcessedReview
from rag.qa import QAEngine


def render_chat_interface(
    product_name: str,
    cleaned_reviews: List[ProcessedReview],
    qa_engine: QAEngine
):
    """
    Render interactive RAG Q&A chat interface with lazy vector indexing
    and cited review excerpt cards.
    """
    st.divider()
    st.subheader("💬 Ask Questions About Product Reviews")
    st.caption("Ask natural-language questions. Answers are generated strictly from vector-similarity review context with verbatim citations.")

    # Lazy Vector Indexing Trigger
    if not st.session_state.get("rag_indexed", False) and cleaned_reviews:
        with st.spinner("⚡ Vectorizing review embeddings into ChromaDB..."):
            qa_engine.index_product_reviews(product_name, cleaned_reviews)
            st.session_state["rag_indexed"] = True

    # Render Historical Messages
    messages = st.session_state.get("messages", [])
    for msg in messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if "sources" in msg and msg["sources"]:
                with st.expander("📚 View Cited Review Sources"):
                    for idx, src in enumerate(msg["sources"], 1):
                        rating_val = src.get("rating")
                        rating_str = f"★ {rating_val}/5" if rating_val and rating_val > 0 else "N/A"
                        score_pct = int(src.get("score", 0.0) * 100)
                        st.markdown(f"**[{idx}] {src.get('source', 'Review').upper()}** (Rating: {rating_str} | Similarity: `{score_pct}%`)")
                        st.caption(f"\"{src.get('text', '')}\"")

    # Chat Input Box
    user_query = st.chat_input("Ask a question (e.g., 'What do users say about customer support or pricing?')")
    if user_query and user_query.strip():
        # Store & render user prompt
        st.session_state.setdefault("messages", []).append({"role": "user", "content": user_query})
        with st.chat_message("user"):
            st.markdown(user_query)

        # Generate Assistant Answer via QAEngine
        with st.chat_message("assistant"):
            with st.spinner("Searching review vectors and synthesizing grounded response..."):
                response = qa_engine.answer_question(
                    product_name=product_name,
                    question=user_query,
                    reviews=cleaned_reviews
                )

                st.markdown(response.answer)

                if response.sources:
                    with st.expander("📚 View Cited Review Sources"):
                        for idx, src in enumerate(response.sources, 1):
                            rating_val = src.get("rating")
                            rating_str = f"★ {rating_val}/5" if rating_val and rating_val > 0 else "N/A"
                            score_pct = int(src.get("score", 0.0) * 100)
                            st.markdown(f"**[{idx}] {src.get('source', 'Review').upper()}** (Rating: {rating_str} | Similarity: `{score_pct}%`)")
                            st.caption(f"\"{src.get('text', '')}\"")

                # Store assistant response in session state
                st.session_state["messages"].append({
                    "role": "assistant",
                    "content": response.answer,
                    "sources": response.sources
                })
