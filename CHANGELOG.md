# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/) and the project
uses [Semantic Versioning](https://semver.org/).

## [0.2.1] — 2026-12-09

### Fixed
- PLACSP after an outage: when it publishes more changes at once than one run
  reads, the older ones are no longer lost. They are kept as a backlog and read
  in the next runs; the report says PLACSP is catching up.
- TED: more than 250 results (after some days without running) are read in up
  to four pages instead of being cut.

## [0.2.0] — 2026-12-04

### Added
- Full TED notices, from the same Search API call: procedure type, estimated
  value (whole and per lot), lots with titles, description, selection criteria,
  awarding criteria with weights, links to the tender documents and the notice
  PDF, contract duration, notice type, "can be done anywhere".
- Exact duplicate detection: a TED notice that links to a PLACSP tender is
  matched by that link. The output lists each duplicate and how it was matched.
- `python -m tender_watch.ted <numbers> --out <file>`: saves the API's answer
  for some notices, to update test data.
- PLACSP: the estimated value, besides the budget.
- Each demo run (`-Demo`) starts from scratch: before, a second demo run found
  nothing new because the snapshot had already been reported.

### Changed
- TED's figure is the estimated value, not the budget: it filters only when it
  is below the profile's minimum; above the maximum it passes with a warning.
- TED copies are compared with every PLACSP tender read in the run, also the
  ones the filters dropped.
- The procedure filter now applies to TED tenders.
- Run instructions (v0.2): how to read TED's estimated values, criteria without
  thresholds and criteria of several lots.

### Fixed
- 0.1 showed the sum of TED's lot values as a budget without VAT.

## [0.1.0] — 2026-12-04

### Added
- `tenders` MCP server: `get_profile`, `find_new_tenders`, `record_assessment`,
  `get_tracking_list`, `save_report`.
- PLACSP reader (Atom + CODICE): lots, CPV codes, places, budget, deadline,
  procedure, solvency criteria with thresholds, awarding criteria, documents.
- TED Search API v3 reader.
- Exact filters in code, duplicate detection between PLACSP and TED, source
  health in every run.
- Excel tracking list: the agent's columns and the team's columns, kept apart;
  waits and retries if the file is open in Excel.
- Run instructions for assessing fit and writing the report.
- Demo mode with a snapshot of real notices and fictional tenders; offline tests.
- `install.ps1` and launchers for Claude Code and Antigravity.
- `save_report` can be called again in the same run to correct the report.
- `python -m tender_watch.check` validates the settings and the profile.

### Fixed (found in the first runs on Windows)
- `install.ps1`: a variable clash (PowerShell names ignore case) and a check that
  Windows PowerShell 5.1 broke by stripping quotes.
- The agent's last message is now in the report language.

## [0.0.1] — 2026-12-04

### Added
- Project skeleton: README, development guide, design decisions and a fictional
  company profile.
