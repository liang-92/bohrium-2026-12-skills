# Literature screening report (generated)

**EXAMPLE (synthetic fixture) — not a formal case result.**

Case: `EXAMPLE-CLEAN-01`  
Status: **success** (complete) — all candidates judged against every recognised criterion

## Counts

| metric | value |
| --- | --- |
| candidates_total | 9 |
| judged | 9 |
| keep | 2 |
| keep_counted | 1 |
| pending | 2 |
| excluded | 5 |
| version_or_duplicate_suppressed | 1 |
| missing_abstract | 1 |
| annotation_conflicts | 1 |
| k | 3 |
| beyond_k | 0 |

## Reading list (top 3)

| rank | id | score | tier | year | title |
| --- | --- | --- | --- | --- | --- |
| 1 | c001 | 95.4 | keep | - | Time-restricted eating and glycaemic control in adults with type 2 diabetes: a r |
| 2 | c003 | 73.97 | pending | - | Time-restricted eating patterns and HbA1c in a prospective cohort of adults with |
| 3 | c008 | 42.74 | pending | - | Time-restricted eating and glycaemic control: a pilot study |

## Needs review

- `c003` — Two reviewers disagree on c003; which label holds and why?
- `c008` — Retrieve the abstract or screen the full text: does c008 study the stated question?

## Excluded

- `c007` — R8: record type is protocol, not a completed research report
- `c006` — R1: exclusion criterion E2 met: explicit constraint from record metadata
- `c004` — R2: inclusion constraint I2 not met ({'design': {'kind': 'design', 'wanted': ['rct', 'cohort'], 'found': 'cross_sectional'}})
- `c009` — R2: inclusion constraint I3 not met ({'year': {'kind': 'year', 'window': {'from': 2018, 'to': 2025}, 'year': 2015}})
- `c005` — R1: exclusion criterion E1 met: explicit constraint from record metadata

## Version and duplicate groups

- G01 (version): preferred `c001`, members c001/preferred, c002/version

## How the order was produced

Score = 100 × (0.50·criteria + 0.20·topic + 0.10·evidence + 0.10·metadata + 0.10·recency) × (0.85 + 0.15·confidence) − penalty.
Ties are broken by score, year, evidence role, confidence, candidate id; k = min(20, max(5, ceil(0.2·n))).
Every tier comes from a named rule (R1–R8); every quote in `evidence` is checked against the record text.

## Uncertainty

- [needs_review] reviewer opinions conflict (reviewer_1=keep, reviewer_2=exclude)
- [needs_review] no abstract in the record; relevance cannot be read
- [missing_metadata] abstract absent; relevance judged from title only
- [version_group] version group G01 merged 2 records
