import streamlit as st
from typing import List, Optional

from models import ProcessedInsights, ProcessedReview
from ui.charts import (
    create_rating_distribution_chart,
    create_volume_trend_chart,
    create_source_breakdown_chart,
    create_sentiment_comparison_chart
)
from export import (
    export_reviews_csv,
    export_insights_csv,
    export_markdown_report,
    export_pdf_report
)


def render_product_header(product_name: str, insights: ProcessedInsights):
    """Render main product dashboard title & top metadata header."""
    col1, col2 = st.columns([3, 1])
    with col1:
        st.subheader(f"📊 Review Intelligence Dashboard: **{product_name}**")
        st.caption(f"LLM Insights Model: `{insights.model_used}` | Generated: `{insights.generated_at.strftime('%Y-%m-%d %H:%M UTC') if hasattr(insights.generated_at, 'strftime') else str(insights.generated_at)}`")
    with col2:
        if insights.average_rating > 0:
            st.metric("Overall Product Score", f"★ {insights.average_rating:.1f} / 5.0")
        else:
            st.metric("Total Reviews Analyzed", insights.total_reviews)


def render_metrics_row(insights: ProcessedInsights):
    """Render top 4 summary metric cards."""
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Total Reviews Analyzed", insights.total_reviews)
    m2.metric("Average Rating", f"★ {insights.average_rating:.1f} / 5.0" if insights.average_rating > 0 else "N/A")
    m3.metric("Top Pain Points", len(insights.pain_points))
    m4.metric("Top Pros Identified", len(insights.pros))


def render_charts_section(insights: ProcessedInsights, reviews: List[ProcessedReview]):
    """Render 2x2 grid of Plotly interactive charts."""
    st.markdown("### 📈 Analytics & Trends")
    
    row1_col1, row1_col2 = st.columns(2)
    with row1_col1:
        fig_rating = create_rating_distribution_chart(insights.rating_distribution)
        st.plotly_chart(fig_rating, use_container_width=True)
    with row1_col2:
        fig_trend = create_volume_trend_chart(reviews)
        st.plotly_chart(fig_trend, use_container_width=True)

    row2_col1, row2_col2 = st.columns(2)
    with row2_col1:
        fig_source = create_source_breakdown_chart(insights.source_counts)
        st.plotly_chart(fig_source, use_container_width=True)
    with row2_col2:
        fig_sentiment = create_sentiment_comparison_chart(insights.sentiment_by_source)
        st.plotly_chart(fig_sentiment, use_container_width=True)


def render_insights_section(insights: ProcessedInsights):
    """Render side-by-side Pain Points (🔴) and Pros (🟢) expandable cards."""
    st.divider()
    col_pains, col_pros = st.columns(2)

    with col_pains:
        st.markdown("### 🔴 Top 10 Pain Points (Ranked)")
        if not insights.pain_points:
            st.info("No distinct pain points identified.")
        else:
            for item in insights.pain_points:
                header_title = f"**{item.rank}. {item.theme}** ({item.frequency} mentions)"
                with st.expander(header_title, expanded=(item.rank <= 3)):
                    st.markdown(f"**Severity Level:** {'🔥' * item.severity} ({item.severity}/5)")
                    if item.source_breakdown:
                        src_str = ", ".join([f"{k.title()}: {v}" for k, v in item.source_breakdown.items()])
                        st.caption(f"**Source Breakdown:** {src_str}")
                    st.markdown(f"**Representative Quote:**")
                    st.caption(f"\"{item.representative_quote}\"")

    with col_pros:
        st.markdown("### 🟢 Top 10 Pros & Praised Features (Ranked)")
        if not insights.pros:
            st.info("No distinct pros identified.")
        else:
            for item in insights.pros:
                header_title = f"**{item.rank}. {item.theme}** ({item.frequency} mentions)"
                with st.expander(header_title, expanded=(item.rank <= 3)):
                    st.markdown(f"**Positive Intensity:** {'⭐' * item.severity} ({item.severity}/5)")
                    if item.source_breakdown:
                        src_str = ", ".join([f"{k.title()}: {v}" for k, v in item.source_breakdown.items()])
                        st.caption(f"**Source Breakdown:** {src_str}")
                    st.markdown(f"**Representative Quote:**")
                    st.caption(f"\"{item.representative_quote}\"")


def render_top_past_year_reviews_section(insights: ProcessedInsights):
    """Render Top 10 Most Relevant Reviews from the past 1 year ranked by theme & keyword overlap."""
    st.divider()
    st.subheader("⭐ Top 10 Most Relevant Reviews (Past 1 Year)")
    st.caption("Reviews from the past 12 months ranked by common keywords and theme frequency across user feedback.")

    top_reviews = getattr(insights, "top_past_year_reviews", [])
    if not top_reviews:
        st.info("No past year review rankings available.")
        return

    for item in top_reviews:
        rank = item.get("rank", 1)
        src = item.get("source", "playstore").upper()
        rating = item.get("rating")
        rating_str = f"★ {rating}/5" if rating and rating > 0 else "N/A"
        date_str = item.get("date", "Recent")
        username = item.get("username", "User")
        matched_kw = item.get("matched_keywords", [])
        text = item.get("text", "")
        sent = item.get("sentiment", "neutral").upper()
        sent_badge = "🟢 POSITIVE" if sent == "POSITIVE" else ("🔴 NEGATIVE" if sent == "NEGATIVE" else "⚪ NEUTRAL")

        kw_tags = ", ".join([f"`{kw}`" for kw in matched_kw]) if matched_kw else "`general feedback`"

        expander_label = f"**#{rank}. [{src}]** {rating_str} — *{date_str} by {username}* | {sent_badge}"
        with st.expander(expander_label, expanded=(rank <= 3)):
            st.markdown(f"**Matched Keywords / Themes:** {kw_tags}")
            st.markdown(f"> \"{text}\"")


def render_export_section(insights: ProcessedInsights, reviews: List[ProcessedReview]):
    """Render report download buttons and product reset action."""
    st.divider()
    st.subheader("📥 Export Intelligence Reports & Raw Data")
    st.caption("Download executive case study reports or raw datasets for secondary research.")

    p_slug = insights.product_name.lower().replace(" ", "_")
    
    col1, col2, col3, col4 = st.columns(4)

    with col1:
        pdf_data = export_pdf_report(insights)
        st.download_button(
            label="📄 Download PDF Report",
            data=pdf_data,
            file_name=f"{p_slug}_intelligence_report.pdf",
            mime="application/pdf",
            use_container_width=True
        )

    with col2:
        md_data = export_markdown_report(insights)
        st.download_button(
            label="📝 Download Markdown Report",
            data=md_data,
            file_name=f"{p_slug}_intelligence_report.md",
            mime="text/markdown",
            use_container_width=True
        )

    with col3:
        insights_csv = export_insights_csv(insights)
        st.download_button(
            label="📊 Download Insights CSV",
            data=insights_csv,
            file_name=f"{p_slug}_insights.csv",
            mime="text/csv",
            use_container_width=True
        )

    with col4:
        reviews_csv = export_reviews_csv(reviews)
        st.download_button(
            label="📁 Download Raw Reviews CSV",
            data=reviews_csv,
            file_name=f"{p_slug}_raw_reviews.csv",
            mime="text/csv",
            use_container_width=True
        )

    st.write("")
    if st.button("🔄 Analyze Another Product", use_container_width=False):
        st.session_state["pipeline_status"] = "idle"
        st.session_state["product_name"] = ""
        st.session_state["raw_reviews"] = []
        st.session_state["cleaned_reviews"] = []
        st.session_state["processed_insights"] = None
        st.session_state["messages"] = []
        st.session_state["rag_indexed"] = False
        st.rerun()
