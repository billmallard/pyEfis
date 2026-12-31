# FRAME2 dry run: the two worse-figure paths

Baseline: the first `pfd-map` entry on the pi5, `cc9c658a66` second, worst repeat **7.69**. Next week's entry: the same figures with `second` scaled by 0.80, worst **6.15** (-1.54). Threshold on this bench for `second`: 6.2% (twice the largest repeat spread, 3.1%, over 3 pairs).

## A. Declared by a merged PR

PR body: `Perf-cost: pfd-map pi5 second -1.5 -- dry run of the declared path`

- Call on `second`: **worse, declared**
- Status: baseline moved (second)
- Accepted as the new baseline: True; the baseline is now `dddddddddd`
- Ledger basis: second worse, declared by 9001
- Issues drafted: 0

## B. Declared by no PR

PR body: `No declaration.`

- Call on `second`: **worse, undeclared**
- Status: held: worse and undeclared (second)
- Accepted as the new baseline: False; the baseline is now `cc9c658a66`
- Ledger basis: -
- Issues drafted: 1

Drafted issue title: **FRAME2: pfd-map on the pi5 worse by an undeclared cost (cc9c658a..dddddddd)**

```
**pfd-map on the pi5: worse, and no merged PR declared it.**

Commit range: `cc9c658a66..dddddddddd` (`dev`). Scene: PFD plus moving map 1920x1080 on a second display.

| Metric | Baseline | Now | Change | Threshold |
|---|---|---|---|---|
| second | 7.69 | 6.15 | -1.54 (-20.0%) | 6.2% |

PRs merged in the range: #9002 DRY RUN: a change that says nothing.

The baseline for this scene and bench stays at `cc9c658a66` until this is explained (a `frame2-accept` record naming the PR) or fixed.
```

