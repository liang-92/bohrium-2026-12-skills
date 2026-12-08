# Submission summary — literature screening and ranking

## What this package does

Turns a candidate literature set into an auditable screening sheet and a deterministic reading order. Every record gets one tier (`keep` / `pending` / `exclude`), a named rule (`R1`–`R8`), criterion-level evidence with verbatim anchors, and a confidence value. Duplicates, preprints/versions and secondary reports are grouped before ranking.

## Platform entry

```bash
bash /skills/weekly-skill/run.sh
```

`run.sh` locates the installed Skill, uses `python3` or `python`, runs `scripts/run_all.py` then `scripts/selfcheck.py`, and exits 0 even when a handled failure is reported inside `result.json`. Direct invocation is equivalent:

```bash
python3 /skills/weekly-skill/scripts/run_all.py --input /input --work /app/work --out /app/output
python3 /skills/weekly-skill/scripts/selfcheck.py --result /app/output/result.json --case /input/case.json
```

`--input` accepts both `/input` and `/input/case.json`. No third-party packages, no network, no writes outside `/app/work` and `/app/output`.

## Outputs

| File | Purpose |
|---|---|
| `result.json` | Full audit record: contract fields, per-candidate judgment, evidence, uncertainty, change log |
| `judge_packet.json` | Compact judge view: status, tier ids, full ranking, counts, groups, evidence coverage, selfcheck (≤20 KB) |
| `screening_report.md` | Human-readable report |
| `work/judgments.json` | Intermediate judgments for review |
| `work/selfcheck.json` | Selfcheck snapshot |

## Reproducibility

```bash
python3 scripts/selftest.py          # 5 fixtures × 2 runs + all-tied + baseline-tied
python3 scripts/replay_platform.py   # clean-directory replay of the platform entry
python3 scripts/compare.py           # Skill vs title baseline vs base-Agent proxy
```

All fixtures are synthetic (`EXAMPLE-*`, authors Example/Sample, DOI `10.5555/ex.*`). `examples/comparison.md` reports local tier accuracy; it is not a platform score and not the official base Agent.

## Known limits

- Reads titles and abstracts only; full-text quality is not judged.
- Lexical matching has limited coverage of synonyms and cross-language records; those tend to land in `pending`.
- Grouping thresholds are empirical.
- The local comparison is a sanity check, not a claim about hidden cases or platform ranking.

## Integrity notes

- No fabricated citations: every quote in `evidence[]` is checked verbatim against the record.
- No claim of human review: `uncertainty[]` is a to-do list, not completed work.
- No platform score is claimed anywhere in this package.
