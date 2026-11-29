# Spot-check — run 20261129T212944Z-r8m2 — CONFIDENTIAL

Fixed sample: the first BP of S01 and of the shards at positions ceil(i x 24 / 10) for i = 2..10 (S05, S08, S10, S12, S15, S17, S20, S22, S24). No web_fetch rows and no page_unreadable rows exist in this run. Pages re-read with aws___read_documentation (2 calls of 5 URLs, max_length 30000, none truncated). Agent-checked, not machine-verified; it confirms the sampled quotes are on the page, not every row.

| BP ID | shard | outcome quote found | tail quote found | total_length row / now | pass |
| --- | --- | --- | --- | --- | --- |
| REL05-BP01 | S01 | yes | yes | 6816 / 6816 | pass |
| REL06-BP01 | S05 | yes | yes | 6580 / 6580 | pass |
| OPS02-BP04 | S08 | yes | yes | 10188 / 10188 | pass |
| REL04-BP01 | S10 | yes | yes | 7483 / 7483 | pass |
| OPS03-BP01 | S12 | yes | yes | 7306 / 7306 | pass |
| OPS07-BP01 | S15 | yes | yes | 11401 / 11401 | pass |
| REL01-BP04 | S17 | yes | yes | 6277 / 6277 | pass |
| REL08-BP01 | S20 | yes | yes | 6937 / 6937 | pass |
| REL10-BP01 | S22 | yes | yes | 9912 / 9912 | pass |
| REL13-BP01 | S24 | yes | yes | 6340 / 6340 | pass |

Totals: 10 sampled, 10 passed, 0 failed, 0 unreadable lines, 0 shards redone. Every sampled antipattern_hit that is not none (REL06-BP01, OPS02-BP04, REL01-BP04, REL10-BP01, REL13-BP01) was also found verbatim under the page's common anti-patterns.
