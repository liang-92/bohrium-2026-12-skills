# Baseline Agent comparison — synthetic example

This is a reproducible baseline record for the example fixtures. It is **not** an official platform score, a hidden-case result, or a claim that a particular external Agent was run.

## What is compared

- **Baseline proxy:** title-only lexical overlap. It ranks by overlap between the research question and the candidate title, then by year and candidate id. It uses no inclusion/exclusion criteria, no abstract evidence check, no confidence, and no duplicate/version grouping.
- **Skill:** the deterministic pipeline in this package (`scripts/run_all.py`), evaluated against the fixture's `expected.json`.

The proxy is deliberately simple so the comparison is reproducible and its failure modes are visible. It is not a tuned straw man, and it does not claim to represent every possible base Agent.

## Inputs and commands

```bash
python3 scripts/baseline.py --input examples/case-01-clean --out /tmp/baseline-case-01.json
python3 scripts/run_all.py --input examples/case-01-clean --work /tmp/work-01 --out /tmp/out-01
python3 scripts/selfcheck.py --result /tmp/out-01/result.json --case examples/case-01-clean/case.json

python3 scripts/baseline.py --input examples/case-04-keyed --out /tmp/baseline-case-04.json
python3 scripts/run_all.py --input examples/case-04-keyed --work /tmp/work-04 --out /tmp/out-04
python3 scripts/selfcheck.py --result /tmp/out-04/result.json --case examples/case-04-keyed/case.json
```

## Recorded results

| Fixture | Candidates | Baseline tier matches | Baseline top-1 | Skill tier matches | Skill top-1 | Skill `selfcheck` |
|---|---:|---:|---|---:|---|---|
| `case-01-clean` | 9 | 2/9 (22.2%) | `c001` | 9/9 (100%) | `c001` | exit 0, 0 problems |
| `case-04-keyed` | 3 | 1/3 (33.3%) | `k001` | 3/3 (100%) | `k001` | exit 0, 0 problems |

Additional label-level observations from the same runs:

- `case-01-clean`: the title-only baseline labels all 9 records `keep`; the expected labels are 2 keep, 2 pending and 5 exclude. It also has no version grouping, so the `c002` preprint is not suppressed behind `c001`.
- `case-04-keyed`: the title-only baseline labels all 3 records `keep`; the expected labels are 1 keep and 2 exclude. The two false keeps are the animal record `k002` and the protocol `k003`.
- Top-1 happens to match in both fixtures, so these examples do **not** show a top-1 gain; the measurable gain is tier accuracy and duplicate handling.
- Skill output for `case-01-clean` is `success/complete`, with the expected version group `G01` (`c001` preferred, `c002` suppressed) and 2 pending records.
- Skill output for `case-04-keyed` is `success/complete`, with `k001` as the only keep and `k002`/`k003` excluded by R1/R8.

## What this does and does not show

It shows that, on the same synthetic inputs and against the same `expected.json`, the Skill's tier labels and duplicate handling are reproducible and materially closer to the stated labels than a title-only proxy. It does **not** prove an official quality gain: the official fixed cases and their labels are not in this repository, and the platform's own baseline is not reproduced here. The table should be read as a local, auditable sanity check, not as a substitute for the platform comparison.

The exact baseline rows, scores and comparison fields are written by `scripts/baseline.py`; rerunning the commands above regenerates them from the input files.
