# Goal 6: Fitting prototype

**Status:** in progress (first version written, not validated)
**Verdict:** (pending)

## Question
Does a bounded, sparse linear fit produce sensible slider values?

## Evidence
Code: [conversion_fit/fit.py](../src/face2sliders/conversion_fit/fit.py), run with `uv run face2sliders fit <photo or .face.json> [--strategy raw|offset] [--holdout 0.2]`. Bounded elastic net via `scipy.optimize.lsq_linear` (the l1 term folds into the ridge rows because weights are non-negative), two-way sliders resolved to one side, slider cap from config, then a refit. Not yet run on photos; to be validated by the user.

## What worked

## What didn't

## Open questions
