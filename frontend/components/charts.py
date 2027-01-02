"""Reusable Plotly figure builders and UI helpers for FinResearch AI."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from frontend.api_client import FinResearchAPIClient


@st.cache_resource
def get_api_client() -> FinResearchAPIClient:
    """Return a shared, cached API client instance across pages."""
    return FinResearchAPIClient()


def build_status_donut_figure(breakdown: dict[str, int]) -> go.Figure:
    """Create a Plotly donut chart of document processing statuses."""
    labels = [k.capitalize() for k in breakdown.keys()]
    values = list(breakdown.values())
    fig = go.Figure(
        data=[
            go.Pie(
                labels=labels,
                values=values,
                hole=0.58,
                textinfo="label+value",
            )
        ]
    )
    fig.update_layout(
        template="plotly_white",
        colorway=["#2864dc", "#16a6a0", "#8b6de9", "#f0a44b"],
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(255,255,255,0)",
        font=dict(family="Inter, sans-serif", color="#34445c"),
        margin=dict(l=10, r=10, t=20, b=10),
        height=280,
        showlegend=True,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
    )
    return fig


def build_financial_metrics_bar(metrics: list[dict], title: str) -> go.Figure:
    """Create a grouped bar chart for reported financial statement figures."""
    valid = [m for m in metrics if m.get("metric_value") is not None]
    df = pd.DataFrame(
        {
            "Metric": [m["display_name"] for m in valid],
            "Value": [m["metric_value"] for m in valid],
            "Statement": [m["statement_type"].replace("_", " ").title() for m in valid],
        }
    )
    fig = px.bar(
        df,
        x="Metric",
        y="Value",
        color="Statement",
        title=title,
        text_auto=".2s",
    )
    fig.update_layout(
        template="plotly_white",
        colorway=["#2864dc", "#16a6a0", "#8b6de9", "#f0a44b"],
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(255,255,255,0)",
        font=dict(family="Inter, sans-serif", color="#34445c"),
        margin=dict(l=15, r=15, t=45, b=20),
        height=350,
        xaxis_title="",
        yaxis_title="Reported Amount",
    )
    return fig


def build_comparison_bar(
    snapshots: list[dict],
    metric_keys: list[str],
    title: str,
) -> go.Figure:
    """Create an interactive grouped Plotly bar chart comparing multiple companies."""
    rows: list[dict[str, object]] = []
    for snap in snapshots:
        label = f"{snap['company_name']} ({snap.get('period_label') or 'N/A'})"
        for key in metric_keys:
            val = snap["metrics"].get(key)
            if val is not None:
                rows.append(
                    {
                        "Company": label,
                        "Metric": key.replace("_", " ").title(),
                        "Value": val,
                    }
                )
    df = pd.DataFrame(rows)
    fig = px.bar(
        df,
        x="Metric",
        y="Value",
        color="Company",
        barmode="group",
        title=title,
        text_auto=".2s",
    )
    fig.update_layout(
        template="plotly_white",
        colorway=["#2864dc", "#16a6a0", "#8b6de9", "#f0a44b"],
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(255,255,255,0)",
        font=dict(family="Inter, sans-serif", color="#34445c"),
        margin=dict(l=15, r=15, t=45, b=20),
        height=380,
        xaxis_title="",
    )
    return fig


def render_disclaimer_banner() -> None:
    """Display the required research and educational non-advice disclaimer."""
    st.caption(
        "Research & Educational Platform Only — Outputs do not constitute personalized investment advice."
    )
