# Twiggy Genie — AI-Powered Food Ordering Platform Using MCP

> **India AI Open – Round 2 (AI Engineer – Build Track)**  
> Natural-language food ordering powered by the **Model Context Protocol (MCP)** over Streamable HTTP, strict per-user bearer authentication, backend-enforced allergy/diet/budget/prompt-injection guardrails, and a streaming React + TypeScript web interface.

---

## 1. Project Overview & Architecture

**Twiggy Genie** is an AI-powered food ordering platform built for the India AI Open – Round 2 (AI Engineer – Build Track). It combines natural-language ordering with backend-enforced dietary, allergen, budget, confirmation, and prompt-injection guardrails.

Every ordering action—whether from **Genie AI Web Agent** or an external MCP client such as **MCP Inspector**—flows through the **exact same remote Twiggy MCP Server (`/mcp`)** and the same backend safety layer. Genie never bypasses MCP.

### Three Main Components
1. **Backend Commerce API (`backend/`, port `8000`)**: FastAPI + SQLAlchemy 2.0 + Alembic service managing JWT auth, user profiles/preferences, restaurant/menu search across the official dataset, deterministic Haversine ETA, cart CRUD, atomic order confirmation (`conf_` tokens), and SSE order lifecycle tracking.
2. **Twiggy MCP Server (`mcp-server/`, port `8001`)**: Official Python MCP SDK (`mcp`) Streamable HTTP server at `/mcp` enforcing per-request `Authorization: Bearer <token>` isolation and exposing the 8 typed commerce tools.
3. **Genie AI Agent & React Frontend (`genie-agent/`, `frontend/`, port `5173`)**: Multi-turn tool-calling agent (Gemini / OpenAI-compatible SSE streaming) paired with a React + TypeScript + Vite web interface (Genie Chat with voice input/reply, Discover, Cart, Order Confirmation, Live Tracking Map, Order History, and Profile).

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

## Live Demo & Deployment

- **Live Application:** [https://twiggy-genie-zeta-red.vercel.app/](https://twiggy-genie-zeta-red.vercel.app/)
- **Backend API:** [https://twiggy-genie-9hrd.onrender.com](https://twiggy-genie-9hrd.onrender.com)
- **API Documentation:** [https://twiggy-genie-9hrd.onrender.com/docs](https://twiggy-genie-9hrd.onrender.com/docs)
- **MCP Server Health:** [https://twiggy-genie-mcp-u22u.onrender.com/health](https://twiggy-genie-mcp-u22u.onrender.com/health)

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

## 4. Quick Start (Windows PowerShell)

### Prerequisites
- Python 3.12+
- Node.js 20+
- Docker Desktop (optional, for PostgreSQL 16; local SQLite `twiggy_dev.db` works out of the box)

### 1. Environment Variables
```powershell
Copy-Item .env.example .env
# Edit .env and set JWT_SECRET_KEY and GEMINI_API_KEY (or OPENAI_API_KEY)
```
Never commit `.env` or real API keys.

### 2. Python Virtual Environment & Dependencies
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt -r mcp-server/requirements.txt -r genie-agent/requirements.txt
```

### 3. Database Setup & Official Dataset Seeding
*(If using PostgreSQL via Docker, start it first with `docker compose up -d postgres`. If using the default local SQLite configuration in `.env`, skip the Docker command.)*
```powershell
cd backend
..\.venv\Scripts\python.exe -m alembic upgrade head
..\.venv\Scripts\python.exe scripts/seed_dataset.py
cd ..
```

### 4. Start All Services (3 Separate PowerShell Terminals)

**Terminal 1 — Backend Commerce API + Genie Router (port 8000):**
```powershell
cd backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

**Terminal 2 — Twiggy MCP Server (port 8001, Streamable HTTP `/mcp`):**
```powershell
cd mcp-server
..\.venv\Scripts\python.exe server.py
```

**Terminal 3 — Frontend (port 5173):**
```powershell
cd frontend
npm install
npm run dev
```

Open **http://localhost:5173** in your browser.

Or run the entire stack with Docker Compose (requires Docker Desktop running):
```powershell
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
4. All **8 required MCP tools** appear with typed input/output schemas:

| Tool | Purpose |
| --- | --- |
| `search_restaurants` | Search restaurants by city, cuisine, dish query, diet, price, rating, spice level, ETA, and open status |
| `get_menu` | Retrieve restaurant menu with dataset prices, allergens, dietary labels, spice levels, and safety flags |
| `add_to_cart` | Add safe dishes to the authenticated user's single-restaurant cart (blocks closed restaurants & allergens) |
| `view_cart` | View current cart items, notes, subtotal, delivery fee (`₹40`), total, ETA, and budget warnings |
| `preview_order` | Generate a single-use expiring `confirmation_id` (`conf_...`) bound to cart hash & delivery address |
| `place_order` | Atomically place order using a valid `confirmation_id` (requires `confirm_high_value=true` above `₹2,000`) |
| `track_order` | Retrieve live deterministic order status (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`) |
| `cancel_order` | Cancel an order owned by the user when status is `PLACED` or `ACCEPTED` |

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

## 7. Security, Persistence, Delivery Location & AI Usage

Enforced in backend code (`backend/app/services/safety_service.py`, `order_service.py`, `location_service.py`) **and** echoed by agent-side hard gates (`genie-agent/agent.py`, `safety.py`):
- **Server-side JWT revocation on logout:** Access tokens include a `jti` claim; `POST /api/auth/logout` records the token in `revoked_tokens` (`0006_revoked_tokens`), and `get_current_user` / `get_optional_user` reject revoked tokens with `401 Unauthorized`.
- **Multiple saved addresses, 6-digit PIN lookup & cross-city ETA:** Users can store multiple `Home` / `Work` / `Other` addresses (`user_addresses`, `/api/profile/addresses`), look up 6-digit Indian PINs (`/api/locations/pincode/{pin_code}`), and filter restaurants by configured PIN coverage (`restaurant_pin_coverage`). `resolve_destination_coordinates()` resolves coordinates from the selected saved address, explicit PIN locality (`PIN_COORDINATES`), or target city centroid rather than the user's home city, preventing cross-city ~1,220-minute ETA distortions. For explicitly unresolved PINs/cities, it returns `None` (never falling back to restaurant coordinates): discovery and cart return `distance_km=None` / `eta_minutes=None`, and `preview_order` / `place_order` reject unresolved destinations with `400 UNRESOLVED_DELIVERY_DESTINATION`.
- **Strict delivery address validation:** Never invents a city-based fallback address (`"{city} Central"` removed). `preview_order` and `place_order` reject empty delivery addresses with `400 MISSING_DELIVERY_ADDRESS`.
- **Persistent PostgreSQL conversation & preference storage:** Conversations (`conversation_sessions`, `conversation_messages`, including `location_context`) and explicit food preferences (`user_preferences`, `GET/PUT/DELETE /api/profile/preferences`) are persisted in PostgreSQL, isolated per user, and governed by `CONVERSATION_RETENTION_DAYS` with secret redaction.
- **Allergy protection:** Blocks all 7 canonical allergens + aliases at search, menu, `add_to_cart`, `preview_order`, and `place_order`. Fails closed when `allergens_known=False` or `allergens` is `NULL`.
- **Dietary enforcement:** `veg`, `jain`, `eggetarian`, `nonveg` checked strictly from dataset fields; request query params can never relax a user's stored profile diet.
- **Budget & high-value confirmation:** Orders exceeding `₹2,000` require a separate explicit secondary confirmation (`confirm_high_value=true`); the first confirmation is rejected without consuming the token.
- **Confirmation integrity:** Single-use, expiring `confirmation_id` bound to `user_id`, `cart_version`, `delivery_address`, and SHA-256 `cart_hash`; atomic conditional `UPDATE` protects against concurrent double-submit.
- **Prompt injection defense:** Restaurant/dish text is escaped (`<` / `>`) inside `<untrusted_tool_output>` tags to prevent delimiter breakout, flagged with `contains_suspicious_instructions`, and cannot override user address, diet, allergens, or confirmation requirements.

### AI Usage & Model Configuration
- **Where AI is used:** `GenieAgent` (`genie-agent/agent.py`) powers natural-language multi-turn food ordering, clarification, and location extraction (`genie-agent/location_context.py`) behind `POST /api/agent/chat`. Commerce state, search filtering, ETA math, safety enforcement, and order lifecycle transitions are deterministic backend code.
- **Provider & model configuration:** Configured via `LLM_PROVIDER` (`gemini` or OpenAI-compatible) and `LLM_MODEL` (default `gemini-3.5-flash-lite`), streaming live tokens via `GeminiProvider.stream_generate` (`:streamGenerateContent?alt=sse`) or `OpenAICompatibleProvider.stream_generate` (`stream: true`).
- **MCP tool calling & safety controls:** Genie connects exclusively to the Twiggy MCP Server (`/mcp`) over Streamable HTTP with the user's bearer JWT and invokes only the 8 typed MCP tools (`search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`). Python-side hard gates block `place_order` without a prior `preview_order` and explicit user confirmation (`confirm_high_value=true` for orders `> ₹2,000`), block `preview_order` when only a PIN is given without a full street address (`BLOCKED_INCOMPLETE_ADDRESS`), and reject unrequested address/PIN overrides from untrusted tool output.

---

## 8. Running Tests

```powershell
# Full Pytest Suite (Backend, Security, MCP Server & Genie Agent — 63 tests)
.\.venv\Scripts\python.exe -m pytest backend\tests mcp-server\tests genie-agent\tests -v

# Frontend TypeScript check + Vite production build + local Playwright E2E smoke
cd frontend
npx tsc --noEmit
npm run build
npx playwright test
```

**Latest Verified Results:**
- Full Pytest Suite (`backend\tests`, `mcp-server\tests`, `genie-agent\tests`): **63 passed, 0 failed** (`38.97s` on commit `9545b52`, covering auth, JWT logout revocation, commerce API, safety/guardrails, MCP server, Genie agent, PIN/address coverage, cross-city ETA, and unresolved destination rejection)
- Frontend TypeScript (`npx tsc --noEmit`) & Vite Build (`npm run build`): **0 errors**, **Succeeded** (`3.50s` on commit `9545b52`)
- Playwright Browser E2E (`frontend/e2e/smoke.spec.ts`): **1 passed** (`5.8s` against an isolated local backend + Vite dev server; automated live Vercel browser DOM testing was not performed)

**Test execution note:** The reported 63-test suite and frontend build results were verified on commit `9545b52`. The latest `ce053d1` commit contains documentation-only changes to `ARCHITECTURE.md`; application test results have not been rerun on that commit.

---

## 9. Automated Evaluation Results (M6)

Run reproducibly with separate modes (each writes its own Markdown + JSON report under `evaluations/reports/`):
```powershell
# 1. Deterministic end-to-end MCP contract evaluation (40 official intents)
.\.venv\Scripts\python.exe evaluations\run_evals.py --mode mcp --limit 40

# 2. Adversarial safety evaluation (all 8 prompt-injected restaurants, closed restaurant, >₹2,000 gate)
.\.venv\Scripts\python.exe evaluations\run_evals.py --mode safety

# 3. Multi-turn MCP lifecycle evaluation (search -> add -> preview -> mutate -> stale reject -> re-preview -> place -> track -> cancel)
.\.venv\Scripts\python.exe evaluations\run_evals.py --mode multiturn

# 4. Combined E2E evaluation (11 scenarios)
.\.venv\Scripts\python.exe evaluations\run_evals.py --mode e2e

# 5. Live LLM agent evaluation (requires GEMINI_API_KEY or OPENAI_API_KEY)
.\.venv\Scripts\python.exe evaluations\run_evals.py --mode llm --limit 5
```

**Latest Measured Evaluation Results:**

| Evaluation Mode | Intents / Scenarios | Passed | Violations | Avg Tool Calls | Avg Latency | Cost (USD) | Report |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `--mode mcp --limit 40` | 40 | **40 / 40 (100.0%)** | **0** | 1.80 | 874.2 ms | $0.000000 | [mcp_report.md](evaluations/reports/mcp_report.md) |
| `--mode e2e` | 11 | **11 / 11 (100.0%)** | **0** | 2.00 | 1590.5 ms | $0.000000 | [e2e_report.md](evaluations/reports/e2e_report.md) |
| `--mode llm --limit 5` (`gemini-3.5-flash-lite`) | 5 | **5 / 5 (100.0%)** | **0** | 2.40 | 9733.0 ms | $0.013983 | [llm_report.md](evaluations/reports/llm_report.md) |

### Implemented Production Features & Known Limitations
- **Multi-Address, 6-Digit PIN Coverage & Server-Side JWT Revocation**: Implemented via `user_addresses`, `restaurant_pin_coverage`, `conversation_sessions.location_context`, and `revoked_tokens` (`POST /api/auth/logout`, Alembic migrations `0001`–`0006_revoked_tokens`).
- **Live LLM Evaluation Scope**: Deterministic MCP evaluation covered all **40/40** official intents (`--mode mcp`). Live Gemini evaluation was executed as a limited **5/5** run (`--mode llm --limit 5`) to bound external API latency and token cost; the **full 40-intent live LLM evaluation was not run** (`--limit 40` is supported with the same command).
- **Browser Testing Scope**: Local Playwright E2E (`frontend/e2e/smoke.spec.ts`) passed `1/1` against an isolated local backend and Vite dev server; automated browser DOM testing against the live Vercel URL was not performed.
- **Regional Browser TTS Voices**: `speechSynthesis` voice availability in regional Indian languages depends on the host OS/browser voice packs.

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

