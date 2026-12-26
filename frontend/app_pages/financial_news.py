"""Module 6: Financial News Research (Public RSS Collection, Date Filtering, Summaries)."""

import streamlit as st

from frontend.api_client import APIError
from frontend.components.charts import get_api_client

st.caption(
    "Collect verified financial news from permitted public RSS feeds. "
    "Publication dates are stored separately from event dates, and summaries never invent unavailable full-article text."
)

client = get_api_client()

try:
    companies = client.list_companies()
except APIError as exc:
    st.error(exc.message, title="Unable to load companies")
    companies = []

company_options = {"None (general topic)": None}
for c in companies:
    company_options[c["name"]] = c["id"]

with st.expander("Fetch latest public RSS news", expanded=True):
    with st.form("fetch_news_form"):
        c1, c2, c3 = st.columns([2, 1.5, 1])
        with c1:
            topic_query = st.text_input(
                "Company or financial topic",
                placeholder="e.g. semiconductor earnings or Apple",
            )
        with c2:
            picked_comp_lbl = st.selectbox("Link to company", list(company_options.keys()))
        with c3:
            max_articles = st.number_input("Max articles", min_value=1, max_value=30, value=8)
        custom_rss = st.text_input(
            "Optional custom public RSS feed URL",
            placeholder="https://...",
        )
        fetch_btn = st.form_submit_button("Fetch public RSS news", type="primary")

    if fetch_btn:
        if not topic_query.strip():
            st.warning("Enter a company name or financial topic.")
        else:
            with st.spinner("Fetching and validating RSS articles..."):
                try:
                    fetched = client.fetch_news(
                        {
                            "query": topic_query.strip(),
                            "company_id": company_options[picked_comp_lbl],
                            "custom_rss_url": custom_rss.strip() or None,
                            "max_articles": int(max_articles),
                        }
                    )
                    st.success(f"Stored/verified {len(fetched)} article(s) from public RSS.")
                except APIError as exc:
                    st.error(exc.message, title="RSS fetch error")

st.divider()
st.subheader("Saved news archive")

f1, f2, f3, f4 = st.columns([2, 1.5, 1, 1])
with f1:
    filter_q = st.text_input("Filter headline/topic", placeholder="Keyword...")
with f2:
    filter_comp_lbl = st.selectbox("Filter by company", ["All"] + [c["name"] for c in companies])
with f3:
    use_dates = st.checkbox("Filter by publication date", value=False)
with f4:
    date_from = st.date_input("From", disabled=not use_dates)
    date_to = st.date_input("To", disabled=not use_dates)

filter_company_id = company_options.get(filter_comp_lbl) if filter_comp_lbl != "All" else None

try:
    articles = client.list_news(
        query=filter_q.strip() or None,
        company_id=filter_company_id,
        date_from=date_from.isoformat() if use_dates else None,
        date_to=date_to.isoformat() if use_dates else None,
    )
except APIError as exc:
    st.error(exc.message, title="Unable to query news archive")
    st.stop()

if not articles:
    st.info("No saved news articles match the current filters.")
    st.stop()

for art in articles:
    with st.container(border=True):
        top_l, top_r = st.columns([4, 1], vertical_alignment="center")
        with top_l:
            st.markdown(f"**{art['title']}**")
            pub_date = (art["published_at"] or "")[:10] or "Unknown"
            st.caption(
                f"Source: {art['source_name']} | Published: {pub_date} | "
                f"Topic: {art.get('topic_query') or 'N/A'}"
            )
        with top_r:
            st.link_button("Open article", art["article_url"], width="stretch")

        if art.get("event_date_note"):
            st.caption(art["event_date_note"])
        if art.get("raw_snippet"):
            st.write(art["raw_snippet"])

        if art.get("ai_summary"):
            st.info(art["ai_summary"], title="AI Snippet Summary")

        if st.button(
            "Summarize headline & snippet with AI",
            key=f"sum_news_{art['id']}",
            icon=":material/summarize:",
        ):
            with st.spinner("Generating snippet summary..."):
                try:
                    client.summarize_news(art["id"])
                    st.rerun()
                except APIError as exc:
                    st.error(exc.message, title="Summarization error")
