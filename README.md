# Tender Watch

An AI agent that watches public tenders every day and tells a company which ones
are worth a look, and why.

It reads new notices from Spain's public procurement platform (PLACSP), including
what regional platforms send to it, from Catalonia's platform (PSCP), and from
the EU's Tenders Electronic Daily (TED), keeps those that match the company's
profile, and writes a report with one card per tender: what is being bought, by
whom, budget, deadline, and how well it fits. A tracking list keeps every
tender found, with a status the team edits (interesting, discarded, bidding).

> **Status:** v0.6 — PLACSP (its own feed and the regional platforms aggregated
> into it), Catalonia's PSCP, and TED (Spain or the whole EU); exact
> filters in code, including keywords for broad CPV codes; fit assessed by the
> model against the profile, its red lines and, for new companies, the solvency
> rules that apply to them; for Catalan tenders, the solvency thresholds
> checked in code against the profile and standing opportunities (dynamic
> purchasing systems); profiles for companies or for one person;
> daily report, Excel tracking list, and a daily scheduled task for several
> profiles with a Windows notification each.

## Principles

- **Official sources only.** PLACSP open data (both feeds), the Generalitat's
  open data for PSCP, and the TED Search API.
- **Code filters, the model judges.** Codes, regions, budget and deadlines are
  filtered in code. The model only assesses fit and writes the cards.
- **Every statement has a source.** Each card links to the official notice, so
  a person can check it. The agent informs a decision; it never makes it.
- **One profile per company (or person).** Profiles are separate files, so the
  same agent can serve several companies, or a consultant, without mixing their
  data. `daily_profiles` in settings.yaml lists the ones the daily task runs;
  `run.ps1 -Profile <name>` runs one by hand.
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
fictional tenders marked "[FICTICIA]". Each demo run starts from scratch; its
files are kept apart (`demo-…`) and never mix with real runs.

For your own company, copy `%LOCALAPPDATA%\tender-watch\profiles\example.yaml` to
`<name>.yaml` in the same folder, describe what you do (and what you do not), set
your CPV codes, regions, budget range and solvency, and set `profile: <name>` in
`%LOCALAPPDATA%\tender-watch\settings.yaml`. Profiles never live in the repository.

Optional profile fields (see `example.yaml`): `legal_form` (`natural_person`
for a self-employed consultant), `countries` (search TED in other EU
countries, or `EU`), `keywords` (broad CPV codes such as all IT or all R&D count
only with one of your words), `founded` (a company under five years old has
different solvency rules), `offerings`, `team` and `red_lines` (conditions you
never accept, such as a perpetual licence). Before the first run of a new
profile, see what TED finds for it and what would pass its filters:

```powershell
& "$env:LOCALAPPDATA\tender-watch\venv\Scripts\python.exe" -m tender_watch.ted --check --days 30
```

For a profile other than the default, set `$env:TW_PROFILE = "<name>"` first.

To see what each PLACSP feed and PSCP hold right now, by region and for
Catalonia's main buyers:

```powershell
& "$env:LOCALAPPDATA\tender-watch\venv\Scripts\python.exe" -m tender_watch.placsp --check
& "$env:LOCALAPPDATA\tender-watch\venv\Scripts\python.exe" -m tender_watch.pscp --check --open   # everything still open
```

### Every day

```powershell
powershell -ExecutionPolicy Bypass -File .\engines\claude\set-token.ps1 -FromWinUpdateGuardian   # or without the switch, to paste a new token
powershell -ExecutionPolicy Bypass -File .\schedule.ps1            # every day at 09:00; -At 08:15 to change it
Start-ScheduledTask -TaskName 'Tender Watch'                        # try it now
```

No administrator rights needed. The task runs as you; if the computer is off at
that time, it runs when you next sign in. Each run is logged in
`%LOCALAPPDATA%\tender-watch\logs`, and a notification shows the summary
(click it to open the report). `.\schedule.ps1 -Remove` deletes the task.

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

- Regional platforms other than Catalonia's reach the agent only through
  PLACSP's aggregation feed, as far as they send their notices to it:
  `python -m tender_watch.placsp --check` shows what arrives.
- Solvency thresholds in euros are checked in code for PSCP (from each
  tender's full notice) and PLACSP. TED gives no thresholds: the card says to
  check the tender documents.
- TED only covers tenders above the EU thresholds. The same tender is often in
  both sources. When TED links to the PLACSP tender, the match is exact;
  otherwise it is matched by buyer, deadline and title, which can occasionally
  miss one.
- PLACSP's open data sometimes stops updating for days. The report warns when
  it is out of date, and when it comes back the agent catches up over the next
  runs without losing changes.
- TED gives the estimated value (with extensions and options), not the budget
  without VAT, and its solvency criteria have no thresholds: those are in the
  tender documents. The report says so.
- If a source fails or has not been updated for 36 hours, the report says so:
  "nothing new" may then mean "no data".

## Roadmap

| Version | Scope |
|---|---|
| 0.1 | PLACSP + TED, filter by profile, fit assessment, daily report, tracking list |
| 0.2 | Full TED notices: estimated value, procedure, lots, selection and awarding criteria; exact PLACSP–TED matching |
| 0.3 | Real company profiles: the whole EU, keywords for broad CPV codes, red lines, new companies |
| 0.4 | Catalonia's platform (PSCP) and PLACSP's aggregation feed; duplicates across sources; daily scheduled task and notification |
| 0.5 | Several daily profiles; profiles for one person (self-employed consultant) |
| 0.6 | PSCP's full notices; solvency checked in code; weekly sweep for standing opportunities (dynamic purchasing systems) |
| next | Decided with the data of the daily runs: a weekly report of who wins contracts in the profile's field; the company's legal purpose and reserved contracts; reading the tender documents (pliegos) |
| later | Regional platforms |

See [`docs/DECISIONS.md`](docs/DECISIONS.md) for the reasoning behind the design.
