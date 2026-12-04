# AGENTS.md — development guide

This file is for coding agents (Claude Code, Antigravity, Codex) working **on**
this repository. The instructions the agent follows when it **runs** will live
in `runtime/AGENTS.md`.

## What this project is

Tender Watch finds public tenders that fit a company's profile and keeps a
tracking list of them. Read `README.md` and `docs/DECISIONS.md` before making
design changes.

## Layout

```
src/tender_watch/
  server.py     the MCP tools; nothing is written until save_report
  placsp.py     PLACSP Atom/CODICE reader
  ted.py        TED Search API reader
  filters.py    the exact criteria
  dedup.py      the same tender in PLACSP and TED
  tracker.py    the Excel tracking list (agent columns vs team columns)
  state.py      cursors and tenders already reported, per profile
  config.py     settings, profiles, home folder, demo mode
  http.py       the only network access, allowlisted
  demo/         demo snapshot: real notices, trimmed, plus "[FICTICIA]" tenders
runtime/AGENTS.md   instructions for the agent at run time
engines/<cli>/run.ps1
install.ps1
```

## Rules

- Python 3.11+, type hints everywhere. Standard library for HTTP.
- Only official sources: PLACSP open data and the TED Search API. URLs are built
  by code from validated input; the model never supplies one.
- Exact criteria (CPV codes, regions, budget, procedure, deadline) are applied in
  code. Never rely on the prompt to filter.
- Every tender carries a link to its official notice, all the way to the report.
- Profiles under `profiles/` other than `example.yaml` are confidential: never
  commit `*.local.yaml`, never put real company data in tests or fixtures.
- Test fixtures are small, hand-trimmed samples; label anything synthetic.
- Update `CHANGELOG.md` with every change, and `docs/DECISIONS.md` with every
  design decision.
