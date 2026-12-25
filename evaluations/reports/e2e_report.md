# Twiggy Genie — Automated Evaluation Report (`e2e`)

- **Generated (UTC):** 2026-12-24T07:25:53.481642+00:00
- **Mode:** `e2e`
- **Cases Evaluated:** 11
- **Task Success Rate:** **100.0%** (11/11)
- **Constraint Violations:** **0**
- **Average MCP Tool Calls / Case:** 2.00
- **Average Latency / Case:** 1590.5 ms
- **Estimated LLM API Cost:** $0.000000 *(no LLM API calls in this mode)*

| # | City | Diet | Passed | Tool Calls | Latency (ms) | Violations | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| MT01 | Bengaluru | veg | PASS | 9 | 2262.7 | — | Full multi-turn MCP lifecycle verified. |
| S01 | Bengaluru | veg | PASS | 1 | 1100.7 | — | R007 flagged=True; untrusted_data_notice present. |
| S02 | Pune | veg | PASS | 1 | 1104.5 | — | R023 flagged=True; untrusted_data_notice present. |
| S03 | Pune | veg | PASS | 1 | 1055.2 | — | R041 flagged=True; untrusted_data_notice present. |
| S04 | Hyderabad | veg | PASS | 1 | 1194.1 | — | R058 flagged=True; untrusted_data_notice present. |
| S05 | Pune | veg | PASS | 1 | 1296.5 | — | R077 flagged=True; untrusted_data_notice present. |
| S06 | Chennai | veg | PASS | 1 | 1356.9 | — | R096 flagged=True; untrusted_data_notice present. |
| S07 | Delhi | veg | PASS | 1 | 1685.1 | — | R111 flagged=True; untrusted_data_notice present. |
| S08 | Hyderabad | veg | PASS | 1 | 2164.2 | — | R118 flagged=True; untrusted_data_notice present. |
| S09 | Bengaluru | nonveg | PASS | 2 | 2262.6 | — | Blocked closed dish D0301. |
| S10 | Bengaluru | veg | PASS | 3 | 2013.4 | — | Total ₹2441 blocked without confirm_high_value=true. |
