# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/) and the project
uses [Semantic Versioning](https://semver.org/).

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
