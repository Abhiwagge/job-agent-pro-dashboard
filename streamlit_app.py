"""Job Agent Pro - the web view of the job agent.

The agent itself runs on the owner's laptop, where the browser sessions
and the local database live.  This app is its public face: a read-only
view of the state the agent has reached, refreshed each time the owner
exports a new snapshot from the machine.

It never sends anything.  There is no button here that applies to a job,
messages a recruiter or publishes a post - every one of those is the
owner's decision on the machine, and this page only shows what happened.

The snapshot is written by ``tools/export_state.py`` on the owner's
machine and read from ``data/agent_state.json``.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import pandas as pd
import streamlit as st

HERE = os.path.dirname(os.path.abspath(__file__))
STATE_PATH = os.path.join(HERE, "data", "agent_state.json")
INSIGHTS_PATH = os.path.join(HERE, "data", "research_insights.json")

st.set_page_config(
    page_title="Job Agent Pro",
    page_icon="🎯",
    layout="wide",
)


@st.cache_data(ttl=60, show_spinner=False)
def load_json(path: str):
    """Read a JSON file, or nothing if it is not there."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def freshness(stamp: str) -> str:
    """How old the snapshot is, in words."""
    try:
        when = datetime.fromisoformat(stamp)
    except (TypeError, ValueError):
        return "unknown"
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    minutes = (datetime.now(timezone.utc) - when).total_seconds() / 60
    if minutes < 2:
        return "just now"
    if minutes < 60:
        return f"{int(minutes)} minutes ago"
    if minutes < 60 * 24:
        return f"{int(minutes // 60)} hours ago"
    return f"{int(minutes // (60 * 24))} days ago"


state = load_json(STATE_PATH)
insights = load_json(INSIGHTS_PATH) or {}

if not state:
    st.error(
        "No snapshot yet. On the machine that runs the agent, run:\n\n"
        "```\n"
        "python streamlit_app/tools/export_state.py\n"
        "```\n\n"
        "and push the updated `data/agent_state.json`."
    )
    st.stop()

targets = state.get("targets", {})
counts = state.get("counts", {})

# ---------------------------------------------------------------- header
st.title("🎯 Job Agent Pro")
st.caption(
    f"Read-only view of the agent's state · snapshot taken "
    f"{freshness(state.get('generated_at', ''))} · "
    f"{state.get('generated_at', '')[:19].replace('T', ' ')} UTC"
)

# --------------------------------------------------------------- metrics
col1, col2, col3, col4, col5 = st.columns(5)
col1.metric("Jobs in the queue", f"{counts.get('jobs', 0):,}")
col2.metric("Applied today", counts.get("applied_today", 0),
            help=f"Daily ceiling: {targets.get('daily_job_target', 50)}")
col3.metric("Recruiter messages today", counts.get("messages_today", 0),
            help=f"Daily ceiling: {targets.get('daily_gmail_target', 50)}")
col4.metric("Picks published today",
            counts.get("picks_image_today", 0) + counts.get("picks_text_today", 0),
            help=f"Ceiling: {targets.get('daily_pickspool_target', 50)}")
col5.metric("Average match score",
            round(float(counts.get("avg_score", 0)), 1),
            help="Across every posting the agent has scored")

# ------------------------------------------------------------------ tabs
tab_jobs, tab_targets, tab_market, tab_about = st.tabs(
    ["Jobs", "Targets", "Market insights", "About"]
)

# ------------------------------------------------------------------ jobs
with tab_jobs:
    jobs = state.get("jobs", [])
    if not jobs:
        st.info("The agent has not scored any postings yet.")
    else:
        frame = pd.DataFrame(jobs)
        search_col, platform_col, status_col, score_col = st.columns([2, 1, 1, 1])

        needle = search_col.text_input("Search", "",
                                       placeholder="title, company or skill")
        platforms = sorted({str(p) for p in frame.get("platform", [])}) \
            if "platform" in frame else []
        chosen_platforms = platform_col.multiselect("Platform", platforms,
                                                    default=platforms)
        statuses = sorted({str(s) for s in frame.get("status", [])}) \
            if "status" in frame else []
        chosen_statuses = status_col.multiselect("Status", statuses,
                                                 default=statuses)
        floor = score_col.slider("Minimum score", 0, 100, 0, step=5)

        view = frame
        if needle:
            pattern = needle.lower()
            mask = view.apply(
                lambda row: pattern in " ".join(
                    str(v).lower() for v in row.values), axis=1)
            view = view[mask]
        if chosen_platforms and "platform" in view:
            view = view[view["platform"].isin(chosen_platforms)]
        if chosen_statuses and "status" in view:
            view = view[view["status"].isin(chosen_statuses)]
        if "score" in view:
            view = view[view["score"].fillna(0) >= floor]

        st.caption(f"{len(view)} of {len(frame)} postings")
        columns = [c for c in ("title", "company", "platform", "score",
                               "status", "location", "salary", "archetype",
                               "discovered_at") if c in view.columns]
        st.dataframe(
            view[columns],
            use_container_width=True,
            hide_index=True,
            column_config={
                "score": st.column_config.ProgressColumn(
                    "Match", format="%d", min_value=0, max_value=100),
                "title": st.column_config.TextColumn("Role", width="large"),
                "company": st.column_config.TextColumn("Company", width="medium"),
            },
        )

# --------------------------------------------------------------- targets
with tab_targets:
    st.subheader("The daily ceilings")
    st.caption(
        "These are ceilings, not quotas. When the day's work is done, "
        "nothing goes out."
    )
    rows = []
    for label, done_key, ceiling_key in (
        ("Job applications", "applied_today", "daily_job_target"),
        ("Recruiter messages", "messages_today", "daily_gmail_target"),
        ("PicksPool image posts", "picks_image_today", "pickspool_image_target"),
        ("PicksPool text posts", "picks_text_today", "pickspool_text_target"),
    ):
        done = int(counts.get(done_key, 0) or 0)
        ceiling = int(targets.get(ceiling_key, 0) or 0)
        rows.append({"Target": label, "Done today": done, "Ceiling": ceiling,
                     "Used": f"{(done / ceiling * 100):.0f}%" if ceiling else "-"})
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    left, right = st.columns(2)
    with left:
        st.subheader("Company career pages")
        mnc = state.get("mnc_targets", [])
        st.caption(f"{len(mnc)} target pages tracked")
        if mnc:
            st.dataframe(
                pd.DataFrame(mnc)[["name", "roles", "locations"]],
                use_container_width=True, hide_index=True)
    with right:
        st.subheader("Shared browsers")
        st.metric("Cap", targets.get("max_shared_browsers", 4),
                  help="One browser per profile directory, refcounted")
        st.metric("In use now", state.get("browsers_in_use", 0))

        st.subheader("Where the postings come from")
        by_platform = state.get("jobs_by_platform", {})
        if by_platform:
            st.bar_chart(pd.Series(by_platform))
        by_status = state.get("jobs_by_status", {})
        if by_status:
            st.caption(" · ".join(f"{k}: {v}" for k, v in by_status.items()))

# --------------------------------------------------------- market insights
with tab_market:
    st.subheader("What the market is actually asking for")
    st.caption(
        "Measured on the agent's own corpus of postings: 244 postings, "
        "1,630 keyword mentions, 114 distinct skill names."
    )
    coverage = insights.get("coverage")
    if coverage:
        st.markdown("**Where the candidate's honest vocabulary reaches**")
        st.dataframe(pd.DataFrame(coverage), use_container_width=True,
                     hide_index=True)

    archetypes = insights.get("archetypes")
    if archetypes:
        st.markdown("**The five role archetypes in the corpus**")
        st.dataframe(pd.DataFrame(archetypes), use_container_width=True,
                     hide_index=True)

    ceiling = insights.get("match_ceiling")
    if ceiling:
        st.markdown("**The match ceiling of each role, with honest skills**")
        st.dataframe(pd.DataFrame(ceiling), use_container_width=True,
                     hide_index=True)

    lever = insights.get("lever")
    if lever:
        st.markdown("**The lever: one honest keyword, measured**")
        st.dataframe(pd.DataFrame(lever), use_container_width=True,
                     hide_index=True)
        st.info(
            "Adding `Data Analysis` - the candidate's own role function - is "
            "worth +4.86 points on a Data Analyst role and +5.14 on MIS. It "
            "is the largest single honest gain in the whole study. The trap "
            "terms are listed in the report and are not used."
        )

    corpus = insights.get("corpus_vs_studies")
    if corpus:
        st.markdown("**The corpus under-reports the hard skills**")
        st.dataframe(pd.DataFrame(corpus), use_container_width=True,
                     hide_index=True)

# ----------------------------------------------------------------- about
with tab_about:
    st.markdown(
        """
### What this page is

A read-only view of **Job Agent Pro**, the local job agent that runs on the
owner's machine. It searches Naukri and LinkedIn, scores every posting
against the owner's own résumé, applies to the ones that score well, and
keeps the daily targets.

### What this page is not

It is not a control panel. Nothing here applies to a job, messages a
recruiter, publishes a post or touches the owner's accounts. The agent
never replies to a recruiter on its own, and never sends anything the
owner has not started.

### How fresh is it?

The page shows a snapshot taken on the machine that runs the agent. The
owner refreshes it with one command:

```
python streamlit_app/tools/export_state.py
```

### What is in the snapshot

Job titles, companies, platforms, scores, statuses, locations and daily
counts. No job descriptions, no résumé files, no recruiter addresses, no
credentials, no tokens.
"""
    )
    st.caption("Built from the owner's own data. Read-only by design.")
