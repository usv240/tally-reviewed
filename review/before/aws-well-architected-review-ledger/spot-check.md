# Spot-check — run 20261129T172244Z-t7q2 — CONFIDENTIAL

Fixed sample: first BP of S01 and of the shards at positions ceil(i x 69 / 10), i = 2..10 (S14, S21, S28, S35, S42, S49, S56, S63, S69). No web_fetch rows and no page_unreadable rows exist in this run, so none were added. Pages re-read fresh with aws___read_documentation (two calls, 5 URLs each, max_length 30000, all truncated false). Matching uses the verbatim rule (whitespace collapsed, markdown emphasis and list markers removed). Agent-checked, not machine-verified.

| BP ID | shard | outcome quote found | tail quote found | total_length row / now | pass |
| --- | --- | --- | --- | --- | --- |
| REL05-BP01 | S01 | yes | yes | 6816 / 6816 | pass |
| SEC08-BP01 | S14 | yes | yes | 6610 / 6610 | pass |
| REL04-BP01 | S21 | yes | yes | 7483 / 7483 | pass |
| OPS02-BP01 | S28 | yes | yes | 7135 / 7135 | pass |
| SEC06-BP01 | S35 | yes | yes | 8018 / 8018 | pass |
| REL06-BP05 | S42 | yes | yes | 4854 / 4854 | pass |
| COST03-BP01 | S49 | yes | yes | 7019 / 7019 | pass |
| SUS01-BP01 | S56 | yes | yes | 5745 / 5745 | pass |
| FND04-BP05 | S63 | yes | yes | 9669 / 9669 | pass |
| FND07-BP01 | S69 | yes | yes | 13547 / 13547 | pass |

Antipattern hits re-confirmed on the page where not none: REL05-BP01, SEC08-BP01, REL04-BP01, REL06-BP05, COST03-BP01.

Totals: 10 sampled, 10 passed, 0 failed, 0 unreadable lines, 0 shards redone.
