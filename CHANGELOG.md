# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/) and the project
uses [Semantic Versioning](https://semver.org/).

## [0.6.0] — 2026-12-21

### Added
- PSCP's full notice for each candidate (the JSON its website loads):
  solvency thresholds in euros, whether the contract is harmonised, awarding
  criteria with weights, bid languages, final guarantee, tender documents.
- Solvency check in code: the thresholds against the profile's turnover and
  similar work (`solvency_check`: meets, does_not_meet, unknown, or not
  applicable to a new company outside harmonised contracts). For PSCP and
  PLACSP. New optional profile field `solvency.similar_work_best_year_eur`.
- PSCP sweep: on a profile's first run and then weekly, every tender still
  open, whenever published, so that dynamic purchasing systems (SDA) and
  framework agreements open for months or years are found.
- `standing` (dynamic purchasing system, framework agreement), with its own
  report section, "Standing opportunities".
- `python -m tender_watch.pscp --check --open`: the sweep, with each
  candidate's solvency check.

### Changed
- Run instructions (v0.6): how to report the solvency check, the full PSCP
  notice and standing opportunities.

## [0.5.0] — 2026-12-21

### Added
- Several profiles every day: `daily_profiles` in settings.yaml; the daily task
  runs each one and shows one notification per profile. `run.ps1 -Profile
  <name>` runs one profile by hand (Claude Code).
- Profiles for one person: `company.legal_form` (`company`, `natural_person`,
  `to_decide`). The run instructions (v0.5) cover what a self-employed person
  needs to bid, and whether one person can deliver the contract.
- `TW_PROFILE`: one run, or one check, for another profile than the default.
- Run instructions: two candidates that look like the same tender (a notice
  published again or corrected) are assessed once, from the newer notice.

### Changed
- `python -m tender_watch.check` validates every daily profile.

## [0.4.0] — 2026-12-20

### Added
- Catalonia's platform (PSCP), read directly from the Generalitat's open data:
  every Catalan contracting authority (the Generalitat, the Barcelona
  metropolitan area, councils, universities...). Calls for tenders still open,
  in the profile's CPV codes; lots joined into one tender. On by default
  (`sources.pscp`). `python -m tender_watch.pscp --check` shows what it holds.
- PLACSP's aggregation feed: tenders that regional platforms and other
  entities send to PLACSP. Own cursor and backlog; ids `PLACSP-AGR-<n>`; on by
  default (`sources.placsp_aggregated`).
- Duplicates across the three sources: TED copies, Catalan tenders also in the
  aggregation feed, PLACSP tenders also in PSCP. The output lists each one
  (`duplicates`: dropped, kept, exact or likely).
- `python -m tender_watch.placsp --check`: what each PLACSP feed holds now, by
  region and for Catalonia's main buyers, and the main feed's date on both
  domains.
- Daily scheduled task: `schedule.ps1` (no administrator rights), `engines\daily.ps1`
  (log per day, notification with the summary), `engines\claude\set-token.ps1`
  (long-lived token, or `-FromWinUpdateGuardian` to copy the one already saved).
- The buyer's city in PLACSP tenders.

### Changed
- PLACSP feeds are read from `contrataciondelsectorpublico.gob.es`, the domain
  Hacienda's open data pages give; the old domain stays allowed.
- Run instructions (v0.4): report each source's state; PSCP tenders.
- The demo has fictional Catalan tenders in PSCP and in the aggregation feed.

## [0.3.0] — 2026-12-09

### Added
- Profiles for real companies:
  - `filters.countries`: search TED in other EU countries, or `EU` for all;
    `regions_nuts` accepts `EU`. Foreign notices show TED's Spanish title and
    their original language.
  - `filters.keywords`: broad CPV codes count only with one of the profile's
    words. TED gets them in its query; then the code looks for them in the
    titles, descriptions and lots of both sources (for TED, in every language).
  - `company.founded`, `offerings`, `team`, `red_lines`.
- Run instructions (v0.3): red lines are absolute; the solvency rules for
  companies under five years old (Spain and the EU); a company that does not
  exist yet cannot bid; tenders from other countries.
- `python -m tender_watch.ted --check`: what TED finds for the active profile
  and what would pass its filters, before its first run. With `--all`, every
  notice found, with its discard reason and the word that matched.
- `.gitignore` keeps any profile other than the example out of the repository.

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
