"""Export the agent's state for the Streamlit app.

Run this on the machine that runs the agent:

    python streamlit_app/tools/export_state.py

It writes ``streamlit_app/data/agent_state.json``, which is what the
Streamlit app reads.  The snapshot is deliberately narrow: job titles,
companies, platforms, scores, statuses, locations and daily counts.  Job
descriptions, résumé files, recruiter addresses, credentials and tokens
are not in it and are never read.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
APP_DIR = os.path.dirname(HERE)
ROOT = os.path.dirname(APP_DIR)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from agent import config  # noqa: E402
from agent import store as store_mod  # noqa: E402

OUT_PATH = os.path.join(APP_DIR, "data", "agent_state.json")

#: The only job fields that leave the machine.
JOB_FIELDS = ("title", "company", "platform", "score", "status", "location",
              "salary", "archetype", "discovered_at", "url")


def build_state() -> dict:
    """Read the agent's state and turn it into the snapshot."""
    st = store_mod.Store(config.DB_PATH)
    rows = st.list_jobs(limit=1000)

    jobs = []
    for row in rows:
        job = {}
        for field in JOB_FIELDS:
            value = row.get(field)
            if value is None:
                continue
            if isinstance(value, (int, float, str, bool)):
                job[field] = value
        jobs.append(job)

    counts = {"jobs": len(jobs)}
    try:
        counts["applied_today"] = int(st.count_today("applications"))
    except Exception:
        counts["applied_today"] = 0
    try:
        counts["messages_today"] = int(st.count_today("messages"))
    except Exception:
        counts["messages_today"] = 0
    try:
        stats = st.stats()
        counts["applications_total"] = int(stats.get("applications", 0))
        counts["messages_total"] = int(stats.get("messages", 0))
        counts["recruiters"] = int(stats.get("recruiters", 0))
        counts["avg_score"] = float(stats.get("avg_score", 0) or 0)
        jobs_by_platform = stats.get("jobs_by_platform", {})
        jobs_by_status = stats.get("jobs_by_status", {})
    except Exception:
        jobs_by_platform, jobs_by_status = {}, {}

    # The store's average can be empty while nothing is applied; the honest
    # number is the mean of the scores the agent actually gave.
    scored = [float(j["score"]) for j in jobs
              if isinstance(j.get("score"), (int, float))]
    if scored and not counts.get("avg_score"):
        counts["avg_score"] = sum(scored) / len(scored)

    picks_image = picks_text = 0
    try:
        from agent import pickspool_daily

        ledger = pickspool_daily.Ledger()
        picks_image = len(ledger.posts("image"))
        picks_text = len(ledger.posts("text"))
    except Exception:
        pass
    counts["picks_image_today"] = picks_image
    counts["picks_text_today"] = picks_text

    targets = {
        "daily_job_target": int(getattr(config, "DAILY_JOB_TARGET", 50)),
        "daily_gmail_target": int(getattr(config, "DAILY_GMAIL_TARGET", 50)),
        "daily_pickspool_target": int(getattr(config, "DAILY_PICKSPOOL_TARGET", 50)),
        "pickspool_image_target": int(getattr(config, "PICKSPOOL_IMAGE_TARGET", 45)),
        "pickspool_text_target": int(getattr(config, "PICKSPOOL_TEXT_TARGET", 5)),
        "max_shared_browsers": int(getattr(config, "MAX_SHARED_BROWSERS", 4)),
    }

    mnc = []
    for entry in (getattr(config, "MNC_CAREER_TARGETS", []) or []):
        mnc.append({
            "name": entry.get("name", ""),
            "roles": entry.get("roles", "") if isinstance(entry.get("roles"), str)
            else ", ".join(entry.get("roles", []) or []),
            "locations": entry.get("locations", "") if isinstance(entry.get("locations"), str)
            else ", ".join(entry.get("locations", []) or []),
            "careers_url": entry.get("careers_url", ""),
        })

    browsers_in_use = 0
    try:
        from agent.browser_pool import BrowserPool

        pool = BrowserPool()
        browsers_in_use = len(pool.active())
    except Exception:
        pass

    archetype_counts = {}
    for job in jobs:
        key = job.get("archetype") or "unclassified"
        archetype_counts[key] = archetype_counts.get(key, 0) + 1

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "counts": counts,
        "targets": targets,
        "jobs_by_platform": jobs_by_platform,
        "jobs_by_status": jobs_by_status,
        "jobs_by_archetype": archetype_counts,
        "browsers_in_use": browsers_in_use,
        "mnc_targets": mnc,
        "jobs": jobs,
    }


def main() -> int:
    payload = build_state()
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    tmp = OUT_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
    os.replace(tmp, OUT_PATH)
    size = os.path.getsize(OUT_PATH)
    print(f"wrote {OUT_PATH}")
    print(f"  jobs           : {payload['counts']['jobs']}")
    print(f"  applied today  : {payload['counts']['applied_today']}")
    print(f"  messages today : {payload['counts']['messages_today']}")
    print(f"  size           : {size:,} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
