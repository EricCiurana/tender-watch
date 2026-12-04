# Tender Watch

An AI agent that watches public tenders every day and tells a company which ones
are worth a look, and why.

It reads new notices from Spain's public procurement platform (PLACSP) and the
EU's Tenders Electronic Daily (TED), keeps those that match the company's
profile, and writes a report with one card per tender: what is being bought, by
whom, budget, deadline, and how well it fits. A tracking list keeps every
tender found, with a status the team edits (interesting, discarded, bidding).

> **Status:** v0.1 — PLACSP and TED, exact filters in code, fit assessed by the
> model, daily report and an Excel tracking list. Run it by hand; scheduling is v0.3.

## Principles

- **Official sources only.** PLACSP open data and the TED Search API.
- **Code filters, the model judges.** Codes, regions, budget and deadlines are
  filtered in code. The model only assesses fit and writes the cards.
- **Every statement has a source.** Each card links to the official notice, so
  a person can check it. The agent informs a decision; it never makes it.
- **One profile per company.** Profiles are separate files, so the same agent can
  serve several companies without mixing their data.
- **Engine-agnostic.** An MCP server plus an `AGENTS.md`, run by Claude Code or
  Antigravity with your own sign-in. Same approach as
  [WinUpdate Guardian](https://github.com/EricCiurana/winupdate-guardian).

## Quick start

Requirements: Windows, Python 3.11+, and Claude Code (or Antigravity CLI) signed in.

```powershell
git clone https://github.com/EricCiurana/tender-watch.git
cd tender-watch
powershell -ExecutionPolicy Bypass -File .\install.ps1
powershell -ExecutionPolicy Bypass -File .\engines\claude\run.ps1 -Demo   # demo snapshot
powershell -ExecutionPolicy Bypass -File .\engines\claude\run.ps1         # today's data
```

The demo uses a fictional company and a snapshot of real notices, plus a few
fictional tenders marked "[FICTICIA]".

For your own company, copy `%LOCALAPPDATA%\tender-watch\profiles\example.yaml` to
`<name>.yaml` in the same folder, describe what you do (and what you do not), set
your CPV codes, regions, budget range and solvency, and set `profile: <name>` in
`%LOCALAPPDATA%\tender-watch\settings.yaml`. Profiles never live in the repository.

Reports go to `%LOCALAPPDATA%\tender-watch\reports`, the tracking list to
`%LOCALAPPDATA%\tender-watch\tracking\<profile>.xlsx`. In the tracking list, the
highlighted columns (status, owner, notes) are yours: the agent never changes them.

## Development

```powershell
pip install -e ".[dev]"
pytest
```

Tests run offline on the packaged demo data and fail if anything touches the network.

## Known limits

- Tenders that regional platforms publish into PLACSP by aggregation reach its
  open data only once a month. Until regional sources are added, the agent can
  miss them or find them late.
- TED only covers tenders above the EU thresholds. The same tender is often in
  both sources; TED copies are matched by buyer, deadline and title, which can
  occasionally miss one.
- If a source fails or has not been updated for 36 hours, the report says so:
  "nothing new" may then mean "no data".

## Roadmap

| Version | Scope |
|---|---|
| 0.1 | PLACSP + TED, filter by profile, fit assessment, daily report, tracking list |
| 0.2 | Read the tender documents (pliegos): solvency and other requirements vs the profile |
| 0.3 | Daily scheduled task and notification |
| later | Regional platforms |

See [`docs/DECISIONS.md`](docs/DECISIONS.md) for the reasoning behind the design.
