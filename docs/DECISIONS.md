# Design decisions

One entry per decision: what was decided and why. New entries go at the bottom.

## 001 — PLACSP and TED first; regional platforms later

PLACSP publishes open data on the tenders of the contracting authorities hosted
on it, updated daily. TED offers a search API that needs no key. Both are
official and documented. Several regions run their own platforms; what they
publish into PLACSP by aggregation reaches its open data only once a month, so
the agent can miss those tenders or see them late. The README says so plainly;
regional sources come later, one by one.

## 002 — A fictional profile in the repository

Development and the demo use a made-up company (`profiles/example.yaml`). Real
profiles live in the agent's home folder, outside the repository (see 008): a
company's turnover, certifications and plans are confidential.

## 003 — In phases: notice data first, tender documents later

v0.1 works with the data in each notice: CPV codes, place of performance,
budget, procedure, deadline. Reading the tender documents (PDFs of very
different quality) and checking solvency requirements is v0.2, once the basic
flow is proven.

## 004 — Code filters, the model judges

CPV codes, regions, budget, procedure and deadline are exact criteria: code
applies them, cheaply and predictably, before the model sees anything. The
model reads what passes and judges fit against the company's own description,
which is where judgement adds value.

## 005 — The tracking list belongs to the team

The agent adds new tenders to the tracking list and updates official facts
(deadline, status of the procedure). The team owns the decision columns
(status, owner, notes): the agent never overwrites them.

## 006 — Built to become an auditor's tool

The intended future is a platform where an auditor or consultant uses these
agents for clients. Two consequences from day one: every statement in a report
links to its official source, so a professional can verify it; and each
company's profile, history and outputs stay separate.

## 007 — Same foundations as WinUpdate Guardian

An MCP server plus instruction files, run by a coding CLI with the user's own
sign-in; the model never builds a URL; limits in code; demo mode; decisions
written down. What both agents end up sharing may become a common library later,
not before it is needed twice.

## 008 — Profiles, state and outputs live outside the repository

Settings, company profiles, what was already reported, the tracking lists and the
reports all live in `%LOCALAPPDATA%\tender-watch`. Updating the code never
touches them, and a real profile cannot be committed by mistake.

## 009 — When a fact is missing, keep the tender and say so

A notice without a budget, a place, or with a procedure code the agent does not
know still passes the filters, with a warning the report explains. Dropping it
silently could hide a real opportunity; one extra card costs a minute.

## 010 — TED: filter what we can verify

The TED query only uses fields checked against the live API. Award and other
notices are recognised because they have no tender deadline, not by a notice
type field that was not verified. The query searches from the last run, one day
back, and relies on the list of tenders already reported to avoid repeats.

## 011 — The same tender in two sources

PLACSP has more detail (solvency, awarding criteria, documents), so it wins. With
no shared identifier, a TED notice counts as a copy when it has the same
deadline, a buyer with a very similar name, and a similar title or a common CPV
code. It is a heuristic: tested, documented, and visible in the report counts.

## 012 — Report the sources' health

On its first sample, PLACSP's open data had not been updated for four days. A
watcher that says "no tenders today" when it has no data is worse than none. Each
run reports when every source was last updated, and the report warns after 36
hours.

## 013 — Fit "none" is remembered, not tracked

Every candidate the model assesses is remembered, so it is not reported again.
Only those with some fit go to the tracking list, which stays useful for the
team. Candidates the model failed to assess go in as "not assessed", so nothing
is lost.

