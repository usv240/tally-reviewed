# The Well-Architected review of Tally

This folder holds the output of the **AWS Well-Architected Review skill** (`aws-well-architected-review`, from Agent Toolkit for AWS), run in Claude Code against this repository at tag `before-review`, the commit that won "Give your Agent a Tool" in October 2026.

| | |
|---|---|
| Run id | `20261129T172244Z-t7q2`, started 2026-11-29T17:22:44Z |
| How the skill was loaded | AWS MCP Server `retrieve_skill`, with every referenced file fetched through it |
| Framework | Live AWS Well-Architected Framework, read at review time with the AWS MCP Server documentation reader: 261 of 261 best-practice pages, Cloud Foundations included |
| Mode | Full, every pillar |
| Business criticality given | High |
| Spot-check | 10 sampled, 10 passed |
| Account access | Read-only Describe, List and Get calls; nothing in AWS was changed |

**The brief given to the skill** included the workload description, the directories, the criticality, and one stated concern: "We want to know where the build is weakest, especially what happens when an AWS dependency fails."

**Files**
- `before/aws-well-architected-review-report.md`: the report as the skill wrote it.
- `before/aws-well-architected-review-ledger/`: the evidence ledger, one file per shard of at most five best practices, plus the spot-check.
- `before/aws-well-architected-review.json`: the machine-readable output, used later to compare a second run.

**Edits made to the skill's output:** one. The AWS account id is replaced with `<account>` everywhere it appeared. Everything else is verbatim, including its formatting.

The run's connection dropped once after the first shard and was resumed in the same session; the report's Coverage Audit records this.
