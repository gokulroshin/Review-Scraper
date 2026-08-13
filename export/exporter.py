import csv
import io
import logging
from typing import List
from fpdf import FPDF

from models import ProcessedReview, ProcessedInsights, Sentiment, Source

logger = logging.getLogger("export.exporter")


def export_reviews_csv(reviews: List[ProcessedReview]) -> str:
    """Export list of ProcessedReview records as a CSV string."""
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=[
        "id", "source", "rating", "date", "sentiment", "sentiment_score", "username", "app_version", "subreddit", "text"
    ])
    writer.writeheader()
    
    for r in reviews:
        src = r.source.value if isinstance(r.source, Source) else str(r.source)
        sent = r.sentiment.value if isinstance(r.sentiment, Sentiment) else str(r.sentiment)
        date_str = r.date.isoformat() if hasattr(r, "date") and r.date else ""
        
        writer.writerow({
            "id": r.id,
            "source": src,
            "rating": r.rating if r.rating is not None else "",
            "date": date_str,
            "sentiment": sent,
            "sentiment_score": r.sentiment_score,
            "username": r.username or "",
            "app_version": r.app_version or "",
            "subreddit": r.subreddit or "",
            "text": r.text
        })
        
    return output.getvalue()


def export_insights_csv(insights: ProcessedInsights) -> str:
    """Export extracted Pain Points, Pros, and Top Past Year Reviews as a CSV string."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Category", "Rank", "Theme_or_Source", "Mentions_or_Rating", "Severity_or_Date", "Representative_Quote_or_Text"])
    
    for p in insights.pain_points:
        writer.writerow([
            "Pain Point", p.rank, p.theme, p.frequency, p.severity, p.representative_quote
        ])
        
    for p in insights.pros:
        writer.writerow([
            "Pro", p.rank, p.theme, p.frequency, p.severity, p.representative_quote
        ])

    for item in getattr(insights, "top_past_year_reviews", []):
        rating_str = f"{item.get('rating')}/5" if item.get("rating") else "N/A"
        writer.writerow([
            "Top Past Year Review", item.get("rank"), item.get("source", "").upper(), rating_str, item.get("date"), item.get("text")
        ])
        
    return output.getvalue()


def export_markdown_report(insights: ProcessedInsights) -> str:
    """Generate an Executive Case Study Markdown Report."""
    md = []
    md.append(f"# Executive Product Review Intelligence Report: {insights.product_name}")
    md.append(f"**Generated:** {insights.generated_at.strftime('%Y-%m-%d %H:%M UTC') if hasattr(insights.generated_at, 'strftime') else str(insights.generated_at)}")
    md.append(f"**Model Used:** `{insights.model_used}`\n")
    
    md.append("## Executive Summary & Key Metrics")
    md.append(f"- **Total Reviews Analyzed:** {insights.total_reviews}")
    md.append(f"- **Average Star Rating:** ★ {insights.average_rating:.1f} / 5.0")
    md.append(f"- **Source Distribution:** Play Store ({insights.source_counts.get('playstore', 0)}), App Store ({insights.source_counts.get('appstore', 0)}), Reddit ({insights.source_counts.get('reddit', 0)})\n")
    
    md.append("## 🔴 Ranked Top Pain Points")
    if not insights.pain_points:
        md.append("_No distinct pain points identified._\n")
    else:
        for p in insights.pain_points:
            md.append(f"### {p.rank}. {p.theme}")
            md.append(f"- **Mentions:** {p.frequency} reviews | **Severity:** {'🔥' * p.severity} ({p.severity}/5)")
            md.append(f"- **Representative Quote:** *\"{p.representative_quote}\"*\n")

    md.append("## 🟢 Ranked Top Pros & Praised Features")
    if not insights.pros:
        md.append("_No distinct pros identified._\n")
    else:
        for p in insights.pros:
            md.append(f"### {p.rank}. {p.theme}")
            md.append(f"- **Mentions:** {p.frequency} reviews | **Positive Intensity:** {'⭐' * p.severity} ({p.severity}/5)")
            md.append(f"- **Representative Quote:** *\"{p.representative_quote}\"*\n")

    top_reviews = getattr(insights, "top_past_year_reviews", [])
    if top_reviews:
        md.append("## ⭐ Top 10 Ranked Reviews (Past 1 Year)")
        for item in top_reviews:
            src = item.get('source', '').upper()
            rating_str = f"★ {item.get('rating')}/5" if item.get('rating') else "N/A"
            date_str = item.get('date', 'Recent')
            kw_str = ", ".join([f"`{kw}`" for kw in item.get('matched_keywords', [])])
            md.append(f"### #{item.get('rank')}. [{src}] ({rating_str}) — {date_str}")
            if kw_str:
                md.append(f"- **Matched Keywords:** {kw_str}")
            md.append(f"- **Review Excerpt:** *\"{item.get('text')}\"*\n")
            
    return "\n".join(md)


def export_pdf_report(insights: ProcessedInsights) -> bytes:
    """Generate a clean PDF report using fpdf2."""
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    epw = pdf.epw  # Effective page width
    
    # Title
    pdf.set_font("Helvetica", "B", 18)
    pdf.cell(w=epw, h=12, text=f"Product Review Intelligence: {insights.product_name}", new_x="LMARGIN", new_y="NEXT", align="L")
    pdf.set_font("Helvetica", "I", 10)
    gen_time = insights.generated_at.strftime('%Y-%m-%d %H:%M UTC') if hasattr(insights.generated_at, 'strftime') else str(insights.generated_at)
    pdf.cell(w=epw, h=6, text=f"Generated on {gen_time} | Model: {insights.model_used}", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(5)
    
    # Key Metrics Section
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(w=epw, h=8, text="Key Summary Metrics", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 11)
    pdf.cell(w=epw, h=6, text=f"- Total Reviews Analyzed: {insights.total_reviews}", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(w=epw, h=6, text=f"- Average Star Rating: {insights.average_rating:.1f} / 5.0", new_x="LMARGIN", new_y="NEXT")
    src_str = f"Play Store: {insights.source_counts.get('playstore', 0)}, App Store: {insights.source_counts.get('appstore', 0)}, Reddit: {insights.source_counts.get('reddit', 0)}"
    pdf.cell(w=epw, h=6, text=f"- Source Breakdown: {src_str}", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(5)
    
    # Pain Points Section
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(w=epw, h=8, text="Top Pain Points", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 11)
    for p in insights.pain_points:
        clean_theme = p.theme.encode('latin-1', 'replace').decode('latin-1')
        clean_quote = p.representative_quote.encode('latin-1', 'replace').decode('latin-1')
        
        pdf.set_font("Helvetica", "B", 11)
        pdf.multi_cell(w=epw, h=6, text=f"{p.rank}. {clean_theme} (Mentions: {p.frequency}, Severity: {p.severity}/5)")
        pdf.set_font("Helvetica", "I", 10)
        pdf.multi_cell(w=epw, h=5, text=f'Quote: "{clean_quote}"')
        pdf.ln(2)
        
    pdf.ln(4)
    
    # Pros Section
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(w=epw, h=8, text="Top Pros & Praised Features", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 11)
    for p in insights.pros:
        clean_theme = p.theme.encode('latin-1', 'replace').decode('latin-1')
        clean_quote = p.representative_quote.encode('latin-1', 'replace').decode('latin-1')
        
        pdf.set_font("Helvetica", "B", 11)
        pdf.multi_cell(w=epw, h=6, text=f"{p.rank}. {clean_theme} (Mentions: {p.frequency}, Intensity: {p.severity}/5)")
        pdf.set_font("Helvetica", "I", 10)
        pdf.multi_cell(w=epw, h=5, text=f'Quote: "{clean_quote}"')
        pdf.ln(2)

    top_reviews = getattr(insights, "top_past_year_reviews", [])
    if top_reviews:
        pdf.ln(4)
        pdf.set_font("Helvetica", "B", 14)
        pdf.cell(w=epw, h=8, text="Top 10 Ranked Reviews (Past 1 Year)", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 11)
        for item in top_reviews:
            clean_txt = item.get('text', '').encode('latin-1', 'replace').decode('latin-1')
            src = item.get('source', '').upper()
            rating_str = f"{item.get('rating')}/5" if item.get('rating') else "N/A"
            pdf.set_font("Helvetica", "B", 10)
            pdf.multi_cell(w=epw, h=5, text=f"#{item.get('rank')}. [{src}] Rating: {rating_str} ({item.get('date')})")
            pdf.set_font("Helvetica", "I", 10)
            pdf.multi_cell(w=epw, h=5, text=f'"{clean_txt}"')
            pdf.ln(2)
        
    return bytes(pdf.output())
