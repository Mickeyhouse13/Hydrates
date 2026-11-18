# MH-100 repository: one active branch

**Default and sole active branch: `main`.** All current MH-100 engineering, CAD, V0.2 STL/STEP, Bambu handoff layouts, and manufacturing-review documents will be consolidated into `main` after the promotion PR passes GitHub checks.

## Why so many branches appeared

17 branches were GitHub push and CAD-binary diagnostic experiments, not alternate reactor designs. Two other branches (`fix/v02-print-mockup-20261118` and `prep/mh100-v02-bambu-github-handoff`) were already merged into `review/tubing-humidity-reconcile`. The review branch contained the complete intended development work.

Do **not** merge diagnostic experiments. Several contain synthetic large files, artificially changed STEP binaries, or diagnostic edits to `.gitignore`. The verified consolidated tree already contains the accepted engineering improvements.

## Archival and deletion

The reviewed branch inventory with exact SHA fingerprints is `docs/repository/branch_consolidation_2026-11-18.json`.

After the main promotion is tested, `scripts/retire_diagnostic_branches.py` checks the current SHA of every obsolete branch and ensures no new unreviewed branches exist. It preserves all 17 divergent diagnostic commits under annotated Git tags `archive/diagnostic-2026-11-18/*` before removing their branch names. Already-merged repair/print branches, and the integrated review branch, are retired **only if their actual heads are ancestors of main**. Changes or branch-name races stop the cleanup rather than deleting an unknown commit.

The main-promotion push launches `.github/workflows/consolidate-mh100-branches.yml`, which must finish the full CAD, source and backend test suites before removing refs.

## Day-to-day usage

Commit improvements to `main` with small, scoped changes and run the full checks. For code reviews, temporary PR branches can be opened, but **delete them automatically after their PR is merged**. Do not keep long-lived alternate development branches for prototype variants; use explicit configuration names, versioned manifests, and artifact folders in the codebase instead.

## Engineering release distinction

Keeping one source branch does **not** mean the laboratory reactor is functionally certified. The V0.2 Bambu 3MF files remain **UNSLICED** and Bambu Studio printer-specific checks remain **NOT TESTED**. The nonfunctional printed V0 mockup is not qualified for pressure, methane, TEC preload, functional cooling or real optical-glass retention. See `docs/prototype_v0_2/GITHUB_PRINT_HANDOFF.md`.
