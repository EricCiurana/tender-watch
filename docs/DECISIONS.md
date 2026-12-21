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
notices are recognised because they have no tender deadline (and, since 0.2, by
their `can-*` notice type, now verified). The query searches from the last run, one day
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


## 014 — The full TED notice comes from the Search API, not from the XML

The plan for 0.2 was to download each notice's eForms XML. The link TED gives
(`ted.europa.eu/en/notice/{number}/xml`) answers any automated client, even one
that identifies as a browser, with "202 Accepted" and an empty body: the website
is protected against bots. Scraping around that would be fragile and against the
site's intent. The Search API, which is meant for programs, accepts about 1,850
fields, including the eForms ones. So the same single call now also asks for the
procedure type, estimated value, lots, description, selection and awarding
criteria, document links and duration. One request a day, no extra hosts.

What TED does not give: solvency thresholds (they are in the tender documents)
and the link between each awarding criterion and its lot (the lists are flat
across lots). The report says so instead of guessing.

## 015 — Estimated value is not the budget

PLACSP gives the budget without VAT; TED gives the estimated value, which also
counts extensions and options, so it is at least the budget, and often several
times it. 0.1 put the sum of TED's lot values in the budget column, which was
wrong. Now TED's figure is kept as `estimated_value_eur` and the filter uses it
only where the answer is certain: below the profile's minimum, the budget is
below too, so the tender is discarded. Above the maximum, the budget may still
fit, so the tender passes with a warning and the model judges it.

## 016 — Exact duplicates first

Many Spanish TED notices link to their tender documents on PLACSP, with the same
`idEvl` as the PLACSP entry. When that link is there, the match is exact and the
heuristic of 011 is not needed. TED copies are also compared with every PLACSP
tender read in the run, not only with the ones that passed the filters, so a
PLACSP tender discarded for its budget does not come back through TED. And as
TED often publishes days after PLACSP, the state remembers the PLACSP tenders in
the profile's CPV codes (link, deadline, buyer, title) until a week after their
deadline: a TED copy that arrives later is still recognised. The
output lists each duplicate and whether the match was exact or likely.

## 017 — PLACSP outages: catch up, do not skip

In December 2026 PLACSP's feed stopped for more than a week, and this has
happened before. When it comes back it may publish days of changes at once:
more pages than one run reads (`max_pages`). 0.2.0 then moved the cursor to the
newest change and the older pages were never read. Now the page where reading
stopped is kept as a backlog, with the old cursor, and the next runs read it with
the pages left after the newest changes, until the gap is closed. As backlog
entries are older than what was already read, an entry is skipped if a newer
version of the same tender was already read after the gap. The report says when
PLACSP is catching up. TED, which can also have more results than one page after
some days without running, now reads up to four pages (1,000 notices).

## 018 — Broad CPV codes need a word, and TED searches it

A niche company (analog chip design, say) gets its tenders under codes that are
huge: all IT services, all software, all R&D. Across the EU that is thousands of
notices a month, nearly all irrelevant. A profile can therefore mark some codes
as broad (`filters.keywords.cpv`) and give words: a tender whose matching codes
are all broad passes only if one of the words appears. For TED the words go into
the query itself, one full text condition per word (`FT~(asic) OR
FT~"circuito integrado" OR ...`): inside a single `FT~(...)` TED requires all
the words, and an `OR` there is accepted but gives wrong results (the first
version of this query found nothing in 90 days). So only notices that mention
the words are downloaded. But TED's full text search is wide: in the first real check, a word
anywhere in a notice brought in telecom services, solar panels and building
works. So the code checks the words again, for both sources, in the titles,
descriptions and lots (for TED in every language they come in, plus TED's
Spanish and English translations of the title): whole words, `*` for any
ending. Specific codes (integrated circuits) need no
word. `python -m tender_watch.ted --check` runs a profile's TED search and its
filters and lists what would reach the model, to tune a profile before its
first run without spending anything on the model.

## 019 — Red lines and new companies are judged by the model, with the rules written down

Some conditions decide a bid on their own: a company may never sell a perpetual
licence or its source code. They are listed in the profile (`company.red_lines`)
and the run instructions make them absolute. Whether a tender requires one is
written in prose, often only in the tender documents, so the code cannot check
it: the model must quote the notice or say it has to be checked. The same goes
for new companies. Spanish law relieves companies under five years old from
proving a record of contracts, but only outside harmonised contracts, and lets
them prove economic solvency by other means; the instructions state these rules
with their articles so the report says what to check, without pretending to be
legal advice. Searching other EU countries (`filters.countries`) is a profile
choice; their notices come with TED's Spanish translation of the title and the
original language is shown.

## 020 — Regional platforms through PLACSP's aggregation feed

Catalan companies bid mostly to Catalan buyers (the Generalitat, the Barcelona
metropolitan area, Sabadell, Terrassa, Mataró, Badalona...), which publish on
their own regional platform, not on PLACSP. Rather than a connector per region,
the agent reads PLACSP's second feed, where regional platforms and other
entities send their notices: same Atom format, updated daily, so the same code
reads it with its own cursor and backlog. Its tenders keep the source "PLACSP"
(they are deduplicated against TED in the same way) with ids `PLACSP-AGR-<n>`.
Which platforms send what is up to them; `python -m tender_watch.placsp --check`
counts what arrives by region and for the main Catalan buyers, so coverage is
measured instead of assumed. A direct connector to a regional platform's own open
data is only worth it if this feed falls short: for Catalonia it did (022).

Both feeds are read from `contrataciondelsectorpublico.gob.es`, the domain
Hacienda's open data pages now give; `contrataciondelestado.es` stays allowed,
as notices and documents still link to it. The check shows the main feed's date
on both domains.

## 021 — The daily task needs no administrator rights

Unlike WinUpdate Guardian, Tender Watch changes nothing on the computer, so its
scheduled task runs as the user with limited rights. It uses the same daily
script pattern (log per day, notification with the summary, click to open the
report) and the same long-lived Claude token stored with DPAPI. As both agents
run as the same Windows user, `set-token.ps1 -FromWinUpdateGuardian` copies the
encrypted token file instead of pasting the token again: it is never decrypted
to the screen or the clipboard.

## 022 — Catalonia's platform, read directly

The first check of the aggregation feed (December 2026) answered the question
of 020: in 850 entries, 758 were Andalusian and 14 Catalan, with none from the
Generalitat, the Barcelona metropolitan area or councils such as Sabadell,
Terrassa, Mataró or Badalona. So Catalonia's platform (PSCP) is read directly,
from the Generalitat's open data portal (Socrata, dataset ybgg-dgi6), where all
of Catalonia's contracting authorities publish. The query asks only for calls
for tenders still open, published since the last run, in the profile's CPV
codes (`starts_with`), so a day is a few requests. Rows of the same tender's
lots are joined into one tender with lots. The data has no solvency or awarding
criteria; the card links to the notice.

The same tender can now arrive three ways. TED copies are dropped in favour of
PLACSP or PSCP; a Catalan tender that also reaches PLACSP's aggregation feed is
kept from PSCP, its source; a tender that PSCP takes from PLACSP is kept from
PLACSP, which has more detail. Tenders of both Spanish platforms are remembered
until their deadline, so a TED copy published days later is still recognised.

## 023 — One agent, several profiles, also for one person

A consultant looking for work in the same sources needs the same machinery:
sources, filters, duplicates, report, tracking list, daily task. A second agent
would duplicate all of it. What changes is who bids, so it goes in the profile
(`company.legal_form`) and in the run instructions: a natural person can bid if
registered as self-employed, proves solvency with personal qualifications and
track record, and above all must be able to deliver the contract alone; signs
that a team is needed lower the fit. The daily task now runs every profile in
`daily_profiles`, one after the other; each run tells the MCP server its profile
through `TW_PROFILE`, set in a per-profile copy of the MCP configuration, so the
profiles never share state, reports or tracking lists.

Not covered: minor contracts, where much of a consultant's public work is. They
are mostly awarded without a call, and the PLACSP feeds exclude them.

## 024 — Solvency is checked in code, from PSCP's full notice

The first real opportunity for a consultant profile (a technical office for
Barcelona's culture institute) looked like a fit until its notice was read: a
harmonised contract asking for 417,267.36 € of annual turnover and 333,813.89 €
of similar work. Those numbers are in PSCP's full notice, which its website
loads as JSON from a public address (`portal-api/documents-publicacio/json/<id>`,
the publication number at the end of the notice link), without JavaScript. The
agent reads it for each PSCP candidate (at most 40 a run) and compares the
thresholds in euros with the profile in code: turnover with the best year,
similar work with the best year's amount or, failing that, the largest contract,
which can only prove that a threshold is met. A company under five years old is
exempt from the record of similar work outside harmonised contracts. The result
is a fact, not a filter: a company that falls short can still bid with another
company's capacities or in a joint venture, and the model says so.

## 025 — A weekly sweep for what is still open

PSCP was asked only for what was published since the last run. Dynamic
purchasing systems, which a company can join at any time while they are open,
are published once and stay open for years, so they never appeared: the
Diputació de Barcelona's system for local digital transformation services, open
until October 2027, was found by hand. Now a profile's first run, and then one
run a week, asks for every tender still open in its CPV codes, whatever its
publication date; what was already reported is not reported again. Such tenders
are marked (`standing`) and reported in their own section.
