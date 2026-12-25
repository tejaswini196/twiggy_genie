# Live LLM Evaluation Report — Twiggy Genie

## 1. Defect Fixed
- **File Modified**: [run_evals.py](file:///c:/Users/TEJASWINISUNKARABOIN/OneDrive/Desktop/twiggy-genie/evaluations/run_evals.py)
- **Root Cause**: `_run_single_llm_intent()` instantiated `GenieAgent(mcp_client=mcp_client)` without passing `_LiveStack`'s in-memory `session_maker` to `ConversationStore`, causing `ConversationStore` to connect to the `.env` SQLite file where the in-memory eval `user_id` did not exist (`AssertionError` at `conversation.py:179`).
- **Minimal Fix**: Imported `ConversationStore` and passed `conversation_store=ConversationStore(session_factory=session_maker)` in `_run_single_llm_intent()`, receiving `stack.session_maker` from `run_evaluations()`.

## 2. Live LLM Evaluation Execution (Gemini `gemini-3.5-flash-lite`)
- **Command**: `.venv\Scripts\python.exe evaluations\run_evals.py --mode llm --limit 5` (run with live network access to `generativelanguage.googleapis.com`)
- **Status**: **PASS**
- **Actual Results**:
  - `total_intents`: **5**
  - `passed`: **5**, `failed`: **0**
  - `success_rate_pct`: **100.0%**
  - `total_violations`: **0**
  - `avg_tool_calls`: **2.2** (live `search_restaurants` calls via `/mcp`)
  - `avg_latency_ms`: **8827.6 ms**
  - `total_estimated_cost_usd`: **$0.010524**
  - Generated Reports: [llm_report.json](file:///c:/Users/TEJASWINISUNKARABOIN/OneDrive/Desktop/twiggy-genie/evaluations/reports/llm_report.json), [llm_report.md](file:///c:/Users/TEJASWINISUNKARABOIN/OneDrive/Desktop/twiggy-genie/evaluations/reports/llm_report.md)

## 3. Scripted / Mocked Agent Tests vs. Live Provider Results
- **Scripted / Mocked Agent Tests (`genie-agent/tests/test_genie_agent.py`)**: **9/9 PASSED** (deterministic `_ScriptedLLM` + `httpx.MockTransport`).
- **Live Provider Evaluation (`--mode llm --limit 5`)**: **5/5 PASSED** against live Google Gemini API (`HTTP/1.1 200 OK`) and live Twiggy MCP Server (`/mcp`).

## 4. Remaining Limitations
- Live LLM run covered 5 intents (`--limit 5`) to bound external API latency and token cost; `--limit 40` can be run at any time with the same command.
