# Job Agent Pro - the web view

A read-only Streamlit app that shows what the local job agent has found
and done. It never applies, sends, replies or publishes: the agent runs on
the owner's machine, and this page only shows the state it reached.

## Run it locally

```
pip install -r requirements.txt
streamlit run streamlit_app.py
```

## Refresh the snapshot

The app reads `data/agent_state.json`. On the machine that runs the agent:

```
python tools/export_state.py
```

That writes a fresh snapshot with the job queue, the scores, the daily
counts and the target ceilings. Push the updated file to this repository
and the app shows it.

## What is never in the snapshot

Job descriptions, résumé files, recruiter email addresses, passwords,
tokens and the sealed credential files. The exporter reads only the
allow-listed fields in `tools/export_state.py`.
