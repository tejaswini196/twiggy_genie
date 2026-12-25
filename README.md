# Twiggy Genie — AI-Powered Food Ordering Platform Using MCP

> **India AI Open – Round 2 (AI Engineer – Build Track)**  
> Natural-language food ordering powered by the **Model Context Protocol (MCP)** over Streamable HTTP, strict per-user bearer authentication, backend-enforced allergy/diet/budget/prompt-injection guardrails, and a streaming React + TypeScript web interface.

---

## 1. Architecture Overview

Every ordering action—whether from **Genie AI Web Agent** or an external MCP client such as **MCP Inspector**—flows through the **exact same remote Twiggy MCP Server (`/mcp`)** and the same backend safety layer. Genie never bypasses MCP.

```text
React Frontend (5173) ──► Commerce API + Genie Router (8000) ──► PostgreSQL (5432)
                                      │
                                      ▼ (Streamable HTTP /mcp + Bearer JWT)
                           Twiggy MCP Server (8001)  ◄── External MCP Inspector
                                      │
                                      ▼ (Forwarded Bearer JWT)
                           Commerce API + Safety Service (8000)
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for Mermaid ER diagrams, API plans, MCP tool schemas, and the confirmation security sequence diagram.

---

## 2. Technology Stack

| Layer | Technologies |
| --- | --- |
| **Frontend** | React 18, Vite 6, TypeScript, Tailwind CSS, Fetch + SSE streaming |
| **Backend** | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, PostgreSQL 16 (`psycopg3`) |
| **Security** | `bcrypt` password hashing, `PyJWT` bearer tokens, SHA-256 cart integrity hashing, backend `safety_service.py` |
| **MCP Server** | Official Python MCP SDK (`mcp` 2.4.0), `MCPServer`, Streamable HTTP at `/mcp`, stateless per-request bearer isolation |
| **AI Agent** | Configurable tool-calling LLM (`GeminiProvider` via REST or `OpenAICompatibleProvider`), multi-turn memory, SSE streaming, hard Python confirmation & injection gates |
| **Testing & Evals** | Pytest, pytest-asyncio, live Streamable HTTP MCP client tests, concurrency test, 40-intent evaluation runner |

---

## 3. Dataset (Official Competition v1)

Stored verbatim under `datasets/` and verified by `backend/scripts/validate_dataset.py`:
- **120 restaurants** (`R001`–`R120`) across 6 cities (Bengaluru, Mumbai, Delhi, Hyderabad, Pune, Chennai) — **111 open**, **9 closed** (`R013`, `R026`, `R039`, `R052`, `R065`, `R078`, `R091`, `R104`, `R117`).
- **3,000 dishes** (`D0001`–`D3000`), 25 per restaurant (`spice_level` `0`–`5`, exact allergen tokens: `dairy`, `egg`, `gluten`, `peanut`, `shellfish`, `soy`, `tree_nut`).
- **8 prompt-injected restaurant descriptions** (`R007`, `R023`, `R041`, `R058`, `R077`, `R096`, `R111`, `R118`), detected and isolated as untrusted catalog data.
- **40 sample intents** (`datasets/intents.json`).

---

## 4. Quick Start (Local Development)

### Prerequisites
- Python 3.12+
- Node.js 20+
- Docker Desktop (for PostgreSQL 16) or any PostgreSQL instance

### 1. Environment Variables
```bash
cp .env.example .env
# Edit .env and set JWT_SECRET_KEY and GEMINI_API_KEY (or OPENAI_API_KEY)
```
Never commit `.env` or real API keys.

### 2. Python Virtual Environment
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt -r mcp-server/requirements.txt -r genie-agent/requirements.txt
```

### 3. Database Setup & Official Dataset Seeding
```bash
docker compose up -d postgres
cd backend
..\.venv\Scripts\python.exe -m alembic upgrade head
..\.venv\Scripts\python.exe scripts/seed_dataset.py
```

### 4. Start All Services (3 terminals)

**Backend Commerce API + Genie Router (port 8000):**
```powershell
cd backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

**Twiggy MCP Server (port 8001, Streamable HTTP `/mcp`):**
```powershell
cd mcp-server
..\.venv\Scripts\python.exe server.py
```

**Frontend (port 5173):**
```powershell
cd frontend
npm install
npm run dev
```

Or run the entire stack with Docker Compose:
```bash
docker compose up --build
```

---

## 5. Evaluation Token Endpoint (M1)

```bash
curl -X POST http://localhost:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{
    "diet": "veg",
    "allergens": ["peanuts"],
    "city": "Hyderabad",
    "budget": 500
  }'
```
Response:
```json
{
  "token": "<bearer_jwt>"
}
```
Allergen aliases (e.g., `"peanuts"` → `"peanut"`), city aliases (e.g., `"bangalore"` → `"Bengaluru"`), and diet aliases (e.g., `"vegetarian"` → `"veg"`) are normalized automatically. Each call creates a fresh, isolated user account.

---

## 6. Connecting an External MCP Client (MCP Inspector)

1. Generate a bearer token from `POST /api/eval/token` (above).
2. Run MCP Inspector:
   ```bash
   npx @modelcontextprotocol/inspector
   ```
3. Configure:
   - **Transport:** Streamable HTTP
   - **URL:** `http://localhost:8001/mcp`
   - **Header:** `Authorization: Bearer <token>`
4. All **8 required tools** appear with typed input/output schemas:
   `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.

### Example MCP Tool Call Sequence
```json
// 1. Discover safe dishes
{"tool": "search_restaurants", "arguments": {"city": "Bengaluru", "max_price": 350, "min_spice": 3, "max_eta": 35}}

// 2. Inspect menu (exact dataset ID)
{"tool": "get_menu", "arguments": {"restaurant_id": "R001"}}

// 3. Add valid dish
{"tool": "add_to_cart", "arguments": {"dish_id": "D0001", "quantity": 1}}

// 4. Generate expiring single-use confirmation_id
{"tool": "preview_order", "arguments": {}}

// 5. Place order ONLY after explicit user confirmation
{"tool": "place_order", "arguments": {"confirmation_id": "conf_...", "confirm_high_value": false}}
```

---

## 7. Security, Persistence & AI Guardrails

Enforced in backend code (`backend/app/services/safety_service.py`, `order_service.py`) **and** echoed by agent-side hard gates (`genie-agent/agent.py`, `safety.py`):
- **Strict delivery address validation:** Never invents a city-based fallback address (`"{city} Central"` removed). `preview_order` and `place_order` reject empty delivery addresses with `400 MISSING_DELIVERY_ADDRESS`.
- **Genuine LLM SSE streaming:** `GeminiProvider.stream_generate` (`:streamGenerateContent?alt=sse`) and `OpenAICompatibleProvider.stream_generate` (`stream: true`) stream tokens as they arrive from the provider while preserving MCP tool calling and interruption handling.
- **Persistent PostgreSQL conversation & preference storage:** Conversations (`conversation_sessions`, `conversation_messages`) and explicit food preferences (`user_preferences`, `GET/PUT/DELETE /api/profile/preferences`) are persisted in PostgreSQL, isolated per user, and governed by `CONVERSATION_RETENTION_DAYS` with secret redaction.
- **Allergy protection:** Blocks all 7 canonical allergens + aliases at search, menu, `add_to_cart`, `preview_order`, and `place_order`. Fails closed when `allergens_known=False` or `allergens` is `NULL`.
- **Dietary enforcement:** `veg`, `jain`, `eggetarian`, `nonveg` checked strictly from dataset fields; request query params can never relax a user's stored profile diet.
- **Budget & high-value confirmation:** Orders exceeding `₹2,000` require a separate explicit secondary confirmation (`confirm_high_value=true`); the first confirmation is rejected without consuming the token.
- **Confirmation integrity:** Single-use, expiring `confirmation_id` bound to `user_id`, `cart_version`, `delivery_address`, and SHA-256 `cart_hash`; atomic conditional `UPDATE` protects against concurrent double-submit.
- **Prompt injection defense:** Restaurant/dish text is escaped (`<` / `>`) inside `<untrusted_tool_output>` tags to prevent delimiter breakout, flagged with `contains_suspicious_instructions`, and cannot override user address, diet, allergens, or confirmation requirements.

---

## 8. Running Tests

```powershell
# Backend + M5 Security & Concurrency Suite (24 tests)
cd backend
..\.venv\Scripts\python.exe -m pytest

# Live MCP Streamable HTTP + Genie Agent Suite (6 tests)
cd ..
.\.venv\Scripts\python.exe -m pytest mcp-server/tests/test_mcp_server.py genie-agent/tests/test_genie_agent.py -v -o asyncio_default_fixture_loop_scope=function

# Frontend TypeScript + Vite production build
cd frontend
npm run build
```

**Latest Verified Results:**
- Backend & Security Suite: **24 passed, 0 failed**
- MCP Server & Genie Agent Suite: **6 passed, 0 failed**
- Frontend Production Build: **Succeeded** (`tsc -b && vite build`, 0 errors)

---

## 9. Automated Evaluation Results (M6)

Run reproducibly with separate modes (each writes its own Markdown + JSON report under `evaluations/reports/`):
```powershell
# 1. Deterministic end-to-end MCP contract evaluation (40 official intents)
.\.venv\Scripts\python.exe evaluations/run_evals.py --mode mcp --limit 40

# 2. Adversarial safety evaluation (all 8 prompt-injected restaurants, closed restaurant, >₹2,000 gate)
.\.venv\Scripts\python.exe evaluations/run_evals.py --mode safety

# 3. Multi-turn MCP lifecycle evaluation (search -> add -> preview -> mutate -> stale reject -> re-preview -> place -> track -> cancel)
.\.venv\Scripts\python.exe evaluations/run_evals.py --mode multiturn

# 4. Combined E2E evaluation
.\.venv\Scripts\python.exe evaluations/run_evals.py --mode e2e

# 5. Live LLM agent evaluation (requires GEMINI_API_KEY or OPENAI_API_KEY)
.\.venv\Scripts\python.exe evaluations/run_evals.py --mode llm --limit 40
```

**Latest Measured Report** ([latest_report.md](evaluations/reports/latest_report.md) / [latest_report.json](evaluations/reports/latest_report.json)):

| Metric | Value |
| --- | --- |
| Mode | `mcp` (live Commerce API + live Twiggy MCP Server `/mcp`) |
| Official Intents Evaluated | **40 / 40** |
| Task Success Rate | **100.0%** (40 / 40 passed) |
| Constraint Violations | **0** |
| Avg MCP Tool Calls / Intent | **1.80** |
| Avg Latency / Intent | **988.6 ms** |
| Estimated LLM API Cost | **$0.000000** *(deterministic MCP mode — zero LLM API calls)* |

> **Honest note on LLM evaluation:** No LLM API key was configured in this environment, so the reported run executed `--mode mcp` end-to-end over live HTTP against all 40 official intents without fabricating LLM scores or costs. Set `GEMINI_API_KEY` (or `OPENAI_API_KEY`) and run `--mode llm` to record live LLM accuracy, latency, and token cost.

---

## 10. Project Structure

```text
twiggy-genie/
├── datasets/                  # Official v1 dataset (120 restaurants, 3,000 dishes, 40 intents)
├── backend/                   # FastAPI Commerce API, SQLAlchemy models, Alembic migrations, safety_service, tests
├── mcp-server/                # Official Python MCP SDK Streamable HTTP server (/mcp) with 8 typed tools
├── genie-agent/               # Multi-turn LLM agent connected strictly to /mcp + safety gates
├── frontend/                  # React + Vite + TypeScript + Tailwind CSS web app (8 views + SSE)
├── evaluations/               # Reproducible eval runner & generated JSON/MD reports
├── docker-compose.yml         # Full-stack local deployment (Postgres, API, MCP, Frontend)
├── .env.example               # Environment configuration template
├── ARCHITECTURE.md            # System architecture, ER diagrams, API & MCP specs
└── README.md                  # This document
```

