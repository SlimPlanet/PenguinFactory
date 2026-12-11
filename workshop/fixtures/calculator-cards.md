# Calculator campaign

Use an independent board and a campaign prefix for each workshop run. Require a human decision on precision, scale, and rounding before approving any card.

| Order | Need | Acceptance starting point | Depends on |
|---|---|---|---|
| 1 | Decimal addition | `0.1 + 0.2` returns the string `0.3` | None |
| 1 | Decimal multiplication | `1.5 × 2` returns `3` under the agreed format | None |
| 2 | Decimal subtraction | `0.1 − 0.2` returns `-0.1` | Shared request contract |
| 2 | Division and zero errors | `6 ÷ 4` yields `1.5`. `6 ÷ 0` yields a typed error | Shared request contract |
| 3 | Operation controls and responsive layout | All approved operations run on a narrow phone viewport | Supported operations |
| 4 | Keyboard interaction | Digits, operation keys, and Enter produce the same result as pointer input | Operation controls |
| 4 | Calculation history | Successful results can be retrieved in order. Decide retention before approval | Supported operations |

Keep the arithmetic modules independent. If two PRs change the dispatch table,
review and merge the first, then rebase the second and rerun its acceptance tests.
