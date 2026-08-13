import plotly.graph_objects as go
import plotly.express as px
from typing import Dict, List, Any
from collections import Counter

from models import ProcessedReview, ProcessedInsights

# Brand Color Palette
COLOR_PLAYSTORE = "#34A853"
COLOR_APPSTORE = "#007AFF"
COLOR_REDDIT = "#FF4500"

COLOR_POSITIVE = "#22C55E"
COLOR_NEUTRAL = "#94A3B8"
COLOR_NEGATIVE = "#EF4444"
COLOR_STAR = "#FBBF24"


def create_rating_distribution_chart(rating_distribution: Dict[int, int]) -> go.Figure:
    """
    Generate a Plotly horizontal bar chart showing 5-star to 1-star review counts.
    """
    stars = [f"{i} Stars" for i in range(1, 6)]
    counts = [rating_distribution.get(i, 0) for i in range(1, 6)]

    fig = go.Figure(
        go.Bar(
            x=counts,
            y=stars,
            orientation="h",
            marker=dict(color=COLOR_STAR, line=dict(color="#D97706", width=1)),
            text=[f"{c} reviews" for c in counts],
            textposition="auto",
            hovertemplate="%{y}: %{x} reviews<extra></extra>"
        )
    )

    fig.update_layout(
        title="<b>Rating Distribution (1-5★)</b>",
        xaxis_title="Number of Reviews",
        yaxis=dict(autorange="reversed"),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#F8FAFC"),
        margin=dict(l=20, r=20, t=40, b=30),
        height=280
    )
    return fig


def create_volume_trend_chart(reviews: List[ProcessedReview]) -> go.Figure:
    """
    Generate a Plotly multi-line trend chart of review volume over time grouped by source.
    """
    if not reviews:
        fig = go.Figure()
        fig.update_layout(title="No monthly trend data available")
        return fig

    # Group counts by YYYY-MM and source
    monthly_data: Dict[str, Dict[str, int]] = {}
    for r in reviews:
        if hasattr(r, "date") and r.date:
            m_str = r.date.strftime("%Y-%m")
        else:
            continue
        
        src = r.source.value if hasattr(r.source, "value") else str(r.source)
        if m_str not in monthly_data:
            monthly_data[m_str] = {"playstore": 0, "appstore": 0, "reddit": 0}
        monthly_data[m_str][src] = monthly_data[m_str].get(src, 0) + 1

    sorted_months = sorted(monthly_data.keys())
    
    ps_counts = [monthly_data[m].get("playstore", 0) for m in sorted_months]
    as_counts = [monthly_data[m].get("appstore", 0) for m in sorted_months]
    rd_counts = [monthly_data[m].get("reddit", 0) for m in sorted_months]

    fig = go.Figure()
    
    fig.add_trace(go.Scatter(
        x=sorted_months, y=ps_counts, mode="lines+markers", name="Google Play",
        line=dict(color=COLOR_PLAYSTORE, width=3)
    ))
    fig.add_trace(go.Scatter(
        x=sorted_months, y=as_counts, mode="lines+markers", name="Apple App Store",
        line=dict(color=COLOR_APPSTORE, width=3)
    ))
    fig.add_trace(go.Scatter(
        x=sorted_months, y=rd_counts, mode="lines+markers", name="Reddit",
        line=dict(color=COLOR_REDDIT, width=3)
    ))

    fig.update_layout(
        title="<b>Monthly Review Volume Trend</b>",
        xaxis_title="Month",
        yaxis_title="Review Count",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#F8FAFC"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(l=20, r=20, t=40, b=30),
        height=280
    )
    return fig


def create_source_breakdown_chart(source_counts: Dict[str, int]) -> go.Figure:
    """
    Generate a Plotly Donut Pie Chart showing source share distribution.
    """
    labels = ["Google Play", "App Store", "Reddit"]
    values = [
        source_counts.get("playstore", 0),
        source_counts.get("appstore", 0),
        source_counts.get("reddit", 0)
    ]
    colors = [COLOR_PLAYSTORE, COLOR_APPSTORE, COLOR_REDDIT]

    fig = go.Figure(
        go.Pie(
            labels=labels,
            values=values,
            hole=0.5,
            marker=dict(colors=colors),
            textinfo="percent+label",
            hovertemplate="%{label}: %{value} reviews (%{percent})<extra></extra>"
        )
    )

    fig.update_layout(
        title="<b>Review Share by Source Platform</b>",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#F8FAFC"),
        margin=dict(l=20, r=20, t=40, b=20),
        height=260
    )
    return fig


def create_sentiment_comparison_chart(sentiment_by_source: Dict[str, Dict[str, int]]) -> go.Figure:
    """
    Generate a Plotly grouped bar chart comparing Positive/Neutral/Negative sentiment breakdown per source.
    """
    sources = ["Google Play", "App Store", "Reddit"]
    keys = ["playstore", "appstore", "reddit"]

    pos_counts = [sentiment_by_source.get(k, {}).get("positive", 0) for k in keys]
    neu_counts = [sentiment_by_source.get(k, {}).get("neutral", 0) for k in keys]
    neg_counts = [sentiment_by_source.get(k, {}).get("negative", 0) for k in keys]

    fig = go.Figure()

    fig.add_trace(go.Bar(
        name="Positive", x=sources, y=pos_counts, marker_color=COLOR_POSITIVE
    ))
    fig.add_trace(go.Bar(
        name="Neutral", x=sources, y=neu_counts, marker_color=COLOR_NEUTRAL
    ))
    fig.add_trace(go.Bar(
        name="Negative", x=sources, y=neg_counts, marker_color=COLOR_NEGATIVE
    ))

    fig.update_layout(
        title="<b>Sentiment Comparison by Source</b>",
        barmode="group",
        xaxis_title="Platform",
        yaxis_title="Count",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#F8FAFC"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(l=20, r=20, t=40, b=30),
        height=260
    )
    return fig
