# Submission summary — literature screening and ranking

## What this package does

Turns a candidate literature set into an auditable screening sheet and a deterministic reading order. Every record gets one tier (`keep` / `pending` / `exclude`), a named rule (`R1`–`R8`), criterion-level evidence with verbatim anchors, and a confidence value. Duplicates, preprints and secondary reports are grouped before ranking, so one work counts once.

## Platform entry

```bash
bash /skills/weekly-skill/run.sh

# equivalent manual form
python3 scripts/run_all.py --input /input --work /app/work --out /app/output
python3 scripts/selfcheck.py --result /app/output/result.json --case /input/case.json
```

`--input` accepts both `/input` and `/input/case.json`. Standard library only, no network, no writes outside `/app/work` and `/app/output`. Output is written before selfcheck runs, so a non-zero selfcheck never loses the result.

## Outputs

| File | Purpose |
|---|---|
| `result.json` | Contract fields plus per-candidate judgment, evidence, uncertainty and change log; carries `result`/`uncertainties` as aliases equal to `main_result`/`uncertainty` |
| `judge_packet.json` | Judge view: status, tier ids, full reading order, counts, groups, evidence coverage, selfcheck (≤20 KB) |
| `screening_report.md` | Human-readable report: counts, top-k, pending list, exclusion reasons, version groups |
| `work/judgments.json` | Per-candidate judgment detail for review |
| `work/selfcheck.json` | Problems and warnings from this run |

## Reproducibility

```bash
python3 scripts/selftest.py          # 7 fixtures × 2 runs plus all-tied and tie-ladder cases
python3 scripts/replay_platform.py   # clean-directory replay of the platform entry
python3 scripts/compare.py           # Skill vs title baseline vs title+abstract proxy
```

`examples/case-01-clean` is the reference run. Counts are explained in the run itself: `keep=2` counts every final keep row, `keep_counted=1` counts only rows with `group.counted=true`, and the difference is `c002`, suppressed by version group `G01`; the same line appears in `screening_report.md` and `change_log`.

All example data are synthetic (`EXAMPLE-*`, authors Example/Sample, DOI `10.5555/ex.*`). `examples/comparison.json` reports local tier agreement against those synthetic labels; the title-level column is a lexical proxy, **not** the platform base Agent, and no platform score is claimed.

## Known limits

- Reads titles and abstracts only; full-text quality is not judged.
- Lexical matching has limited coverage of synonyms and cross-language records; those tend to land in `pending`.
- Grouping thresholds are empirical and documented in `SKILL.md`.
- The local comparison is a sanity check, not a claim about hidden cases or platform ranking.

## Integrity notes

- No fabricated citations: every quote in `evidence[]` is checked verbatim against the record.
- No claim of human review: `uncertainty[]` is a to-do list, not completed work.
- No platform score is claimed anywhere in this package.
- Public copy: https://github.com/liang-92/bohrium-2026-12-skills/tree/main/challenge-2dd1f64c (commit `e05c64b`, anonymous HTTP 200).
