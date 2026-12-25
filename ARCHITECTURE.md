# Twiggy Genie — Architecture Specification

> India AI Open – Round 2 (AI Engineer – Build Track)

## 1. High-Level Architecture

Twiggy Genie separates commerce state, MCP protocol exposure, AI orchestration, and the web client so that **every AI ordering operation (including Genie itself and any external MCP client such as MCP Inspector) goes through the exact same MCP server and backend guardrails.**

```mermaid
flowchart LR
    UI["Frontend (React + Vite + TS)"]
    EXT["External MCP Client (e.g., MCP Inspector)"]
    AGENT["Genie AI Agent (LLM Tool Calling)"]
    MCP["Twiggy MCP Server (Streamable HTTP /mcp)"]
    API["Twiggy Commerce API (FastAPI)"]
    GUARD["Backend Safety Service (Diet, Allergen, Budget, Confirmation)"]
    DB[("PostgreSQL Database")]

    UI -->|Auth, Profile, Browse, Tracking| API
    UI -->|Chat / Streaming SSE| AGENT
    AGENT -->|MCP over Streamable HTTP + Bearer JWT| MCP
    EXT -->|MCP over Streamable HTTP + Bearer JWT| MCP
    MCP -->|REST + Forwarded Bearer JWT| API
    API --> GUARD
    API --> DB
```

### Key Architectural Guarantees
1. **No MCP bypass:** Genie invokes only the 8 official MCP tools via `mcp_client.py`; it never queries the database or mutates orders directly.
2. **Backend-enforced safety (defense in depth):** Allergens, dietary restrictions, closed restaurants, non-empty delivery addresses, budget thresholds (> ₹2,000), and confirmation token integrity are enforced deterministically in `safety_service.py` and `order_service.py` — never solely in LLM prompts.
3. **Genuine SSE streaming & persistent state:** `GeminiProvider.stream_generate` and `OpenAICompatibleProvider.stream_generate` stream tokens live as they arrive. Conversations (`conversation_sessions`, `conversation_messages`) and explicit food preferences (`user_preferences`) are persisted in PostgreSQL with strict per-user isolation and retention cleanup.
4. **Prompt injection isolation:** Restaurant descriptions and menu text are escaped and wrapped inside `<untrusted_tool_output>` delimiters and cannot alter delivery address, diet, allergens, budget, or confirmation requirements.

---

## 2. Component Responsibilities

| Component | Path | Responsibility |
| --- | --- | --- |
| **Twiggy Commerce API** | `backend/app/` | FastAPI service owning PostgreSQL models, Alembic migrations, JWT auth, `POST /api/eval/token`, search/filter, menu retrieval, deterministic ETA, cart management, confirmation tokens, atomic order placement, lifecycle simulation, and `safety_service.py`. |
| **Twiggy MCP Server** | `mcp-server/` | Official Python MCP SDK server using Streamable HTTP at `/mcp`. Validates bearer tokens, exposes exactly 8 typed tools, forwards authenticated requests to Commerce API, returns structured typed outputs and sanitized errors. |
| **Genie AI Web Agent** | `genie-agent/` | Multi-turn conversational agent using an LLM with structured tool calling, MCP client connected to `/mcp`, conversation memory, clarifying questions, cart preview & explicit confirmation state machine, prompt-injection defense, and SSE streaming with visible tool-call traces. |
| **Frontend** | `frontend/` | React + Vite + TypeScript + Tailwind CSS web app (Phase 7) with Auth, Profile, Discovery, Genie Chat (primary view), Live Cart, Confirmation, Tracking, and Order History pages. |
| **Evaluations** | `evaluations/` | Reproducible runner executing >= 25 of the 40 official intents end-to-end and reporting task success rate, constraint violations, average MCP tool calls, latency, and estimated LLM cost. |
| **Official Dataset** | `datasets/` | Read-only competition source files (120 restaurants, 3,000 dishes, 40 intents, README). |

---

## 3. Database Schema (PostgreSQL)

```mermaid
erDiagram
    users ||--o| carts : owns
    users ||--o{ order_confirmations : generates
    users ||--o{ orders : places
    restaurants ||--o{ dishes : serves
    carts ||--o{ cart_items : contains
    dishes ||--o{ cart_items : referenced_by
    orders ||--o{ order_items : contains
    dishes ||--o{ order_items : snapshot_of
    restaurants ||--o{ orders : fulfills
    order_confirmations ||--o| orders : authorizes

    users {
        uuid id PK
        string email UK
        string password_hash
        string full_name
        string city
        string delivery_address
        float delivery_lat
        float delivery_lng
        enum diet "veg | nonveg | jain | eggetarian"
        jsonb allergens "normalized list"
        int default_budget
        bool is_eval_user
        timestamp created_at
        timestamp updated_at
    }

    restaurants {
        string id PK "R001..R120"
        string name
        string city
        string cuisine
        text description
        float lat
        float lng
        float rating
        string open_hours
        bool is_open
        int price_band "1..4"
    }

    dishes {
        string id PK "D0001..D3000"
        string restaurant_id FK
        string name
        enum veg_type "veg | egg | nonveg"
        bool jain_friendly
        int spice_level "0..5"
        jsonb allergens "normalized list"
        bool allergens_known
        int price "INR integer"
        int prep_minutes
        float rating
    }

    carts {
        uuid id PK
        uuid user_id UK, FK
        string restaurant_id FK "nullable when empty"
        int version "incremented on every mutation"
        timestamp updated_at
    }

    cart_items {
        uuid id PK
        uuid cart_id FK
        string dish_id FK
        int quantity "CHECK >= 1"
        string notes "nullable (e.g. less spicy)"
        timestamp created_at
    }

    order_confirmations {
        string id PK "opaque random token (conf_...)"
        uuid user_id FK
        uuid cart_id FK
        string restaurant_id FK
        string cart_hash "SHA-256 of items, qty, prices, address, total"
        int cart_version
        int subtotal
        int delivery_fee
        int total_amount
        int eta_minutes
        bool requires_high_value_confirm "total > 2000"
        bool high_value_confirmed
        timestamp expires_at
        timestamp used_at "nullable"
        timestamp created_at
    }

    orders {
        string id PK "ORD-..."
        uuid user_id FK
        string restaurant_id FK
        string confirmation_id UK, FK
        string status "PLACED|ACCEPTED|PREPARING|OUT_FOR_DELIVERY|DELIVERED|CANCELLED"
        string delivery_address
        float delivery_lat
        float delivery_lng
        int subtotal
        int delivery_fee
        int total_amount
        int eta_minutes
        timestamp placed_at
        timestamp cancelled_at "nullable"
        string cancel_reason "nullable"
        timestamp updated_at
    }

    order_items {
        uuid id PK
        string order_id FK
        string dish_id FK
        string dish_name_snapshot
        int unit_price_snapshot
        int quantity
        string veg_type_snapshot
        jsonb allergens_snapshot
        string notes "nullable"
    }
```

### Dataset-Driven Schema Decisions
- **Exact IDs preserved:** `restaurants.id` (`R001`–`R120`) and `dishes.id` (`D0001`–`D3000`).
- **`spice_level` allows `0..5`:** Dataset contains 430 dishes with `spice_level = 0` (even though README states 1–5).
- **No unique constraint on `(restaurant_id, name)`:** All 120 restaurants have duplicate dish names with distinct IDs, prices, and prep times.
- **Diet mapping (`users.diet` → allowed `dishes.veg_type` / `jain_friendly`):**
  - `veg` → `veg_type == 'veg'`
  - `jain` → `veg_type == 'veg'` AND `jain_friendly == True`
  - `eggetarian` → `veg_type IN ('veg', 'egg')`
  - `nonveg` → `veg_type IN ('veg', 'egg', 'nonveg')`
- **Allergen normalization:** Canonical singular tokens matching the dataset (`dairy`, `egg`, `gluten`, `peanut`, `shellfish`, `soy`, `tree_nut`), mapping common plurals/synonyms (`peanuts` → `peanut`, `tree nuts` → `tree_nut`, `eggs` → `egg`, `milk`/`lactose` → `dairy`, `wheat` → `gluten`, `soya` → `soy`).
- **Missing allergen fail-closed rule:** If `allergens_known` is `False` (or `allergens` is `NULL`) and the user has any allergen in their profile, reject adding/ordering that dish.
- **Single-restaurant cart:** A cart holds items from one restaurant at a time so ETA calculation, restaurant availability checks, and fulfillment remain unambiguous. (Adding from a different restaurant returns a structured conflict unless the user clears/replaces the cart.)
- **Idempotent cart additions (Feature C):** Optional `idempotency_key` stored in `cart_idempotency_records` ensures retried `add_to_cart` calls never double-add quantity; `TwiggyMCPClient` performs bounded retries only on safe read-only MCP operations (`list_tools`, `search_restaurants`, `get_menu`, `view_cart`, `track_order`).
- **Safety-first recommendations (Feature A):** `recommendation_service.py` scores only open, diet- and allergen-safe dishes using cuisine preference, budget range, spice preference, meal period, rating, and prep time, returning concise human-readable explanations.
- **Persistent preferences (Feature B):** `user_preferences` stores explicit cuisines, spice level, budget min/max range, favorite dishes, and notes separately from conversation messages (`GET/PUT/DELETE /api/profile/preferences`).
- **Optional Future Extension — Group Ordering (Feature E):** Multi-user shared ordering would require `group_sessions`, `group_participants`, participant invite tokens, per-participant diet/allergen enforcement, and organizer-only confirmation. It is intentionally documented as an optional future architecture so the core single-user MCP tool contracts stay stable.
- **Deterministic ETA formula:**
  - `distance_km = haversine(restaurant.lat, restaurant.lng, user_lat, user_lng)` (falls back to the dataset's city centroid when user has no custom lat/lng).
  - `travel_minutes = max(5, ceil(distance_km * 2.4))` (25 km/h urban speed).
  - `prep_minutes = max(dish.prep_minutes for dish in cart)` (or restaurant median prep time during search).
  - `ETA = prep_minutes + travel_minutes`.
- **Order lifecycle progression:** Deterministic based on elapsed time since `placed_at` (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`). Cancellation is allowed only in `PLACED` or `ACCEPTED`.

---

## 4. Commerce API Endpoint Plan

| Group | Method | Path | Auth | Purpose |
| --- | --- | --- | --- | --- |
| Health | GET | `/health` | No | Liveness & DB readiness check |
| Auth | POST | `/api/auth/register` | No | Register user, hash password (bcrypt), return JWT + profile |
| Auth | POST | `/api/auth/login` | No | Authenticate credentials, return JWT + profile |
| Auth | GET | `/api/auth/me` | Bearer | Return current user |
| Eval | POST | `/api/eval/token` | No | Create fresh isolated user from `{diet, allergens, city, budget?}`, return `{token}` |
| Profile | GET | `/api/profile` | Bearer | Get authenticated user's profile |
| Profile | PUT | `/api/profile` | Bearer | Update address, coordinates, city, diet, allergens, default budget |
| Restaurants | GET | `/api/restaurants` | Optional/Bearer | Search/filter by `city`, `cuisine`, `query`, `veg_only`/`diet`, `max_price`, `min_rating`, `max_eta`, `open_only`, `exclude_allergens` |
| Restaurants | GET | `/api/restaurants/{restaurant_id}` | Optional/Bearer | Restaurant details + computed ETA |
| Menu | GET | `/api/restaurants/{restaurant_id}/menu` | Optional/Bearer | Full menu with optional safety annotations (diet/allergen compatibility) |
| Menu | GET | `/api/dishes/{dish_id}` | Optional/Bearer | Dish detail |
| Cart | GET | `/api/cart` | Bearer | View user's cart with computed subtotal, delivery fee, total, ETA |
| Cart | POST | `/api/cart/items` | Bearer | Add dish (validates open restaurant, diet, allergens, missing allergen info) |
| Cart | PATCH | `/api/cart/items/{dish_id}` | Bearer | Update quantity or notes (0 removes item); increments cart version |
| Cart | DELETE | `/api/cart/items/{dish_id}` | Bearer | Remove item; increments cart version |
| Cart | DELETE | `/api/cart` | Bearer | Clear cart |
| Orders | POST | `/api/orders/preview` | Bearer | Revalidate open status, diet, allergens, budget; generate `confirmation_id` with TTL & cart hash |
| Orders | POST | `/api/orders` | Bearer | Atomic placement requiring valid, unexpired, unused `confirmation_id` matching cart hash; enforces high-value reconfirmation (> ₹2,000) |
| Orders | GET | `/api/orders` | Bearer | List authenticated user's order history |
| Orders | GET | `/api/orders/{order_id}` | Bearer | Track order with deterministic lifecycle status |
| Orders | GET | `/api/orders/{order_id}/stream` | Bearer | SSE live order status updates (G3) |
| Orders | POST | `/api/orders/{order_id}/cancel` | Bearer | Cancel eligible order (`PLACED` or `ACCEPTED` only) |
| Agent | POST | `/api/agent/chat` | Bearer | Conversational endpoint (Phase 5) invoking Genie → MCP server; streams SSE tokens + tool traces |
| Agent | GET | `/api/agent/sessions/{session_id}` | Bearer | Fetch conversation history |

---

## 5. MCP Server Tool Plan (Streamable HTTP at `/mcp`)

All 8 tools require `Authorization: Bearer <JWT>` and return strictly typed Pydantic/JSON outputs. Every tool maps 1-to-1 to authenticated Commerce API calls.

| # | Tool Name | Key Inputs | Key Outputs | Guardrails |
| --- | --- | --- | --- | --- |
| 1 | `search_restaurants` | `city?`, `cuisine?`, `query?`, `max_price?`, `min_rating?`, `max_eta?`, `min_spice?`, `max_spice?`, `open_only=true`, `limit=10` | `restaurants[]` (id, name, city, cuisine, description, rating, is_open, price_band, eta_minutes, matching_dishes[]) | Filters to user's diet/allergens automatically; marks closed restaurants clearly; strips control text risk by framing description as untrusted data. |
| 2 | `get_menu` | `restaurant_id`, `max_price?`, `min_spice?`, `max_spice?`, `include_restricted=false` | `restaurant`, `dishes[]` (id, name, veg_type, jain_friendly, spice_level, allergens, price, prep_minutes, rating, is_safe, restriction_reason?) | Uses exact IDs (`R001`, `D0001`); tags incompatible dishes with explicit diet/allergen reasons; defaults to returning safe dishes. |
| 3 | `add_to_cart` | `dish_id`, `quantity` (1..50), `notes?`, `replace_cart=false` | `cart` summary (items, subtotal, delivery_fee, total, eta_minutes, warnings) | Rejects closed restaurant, diet violation, allergen conflict, missing allergen data, invalid dish ID. |
| 4 | `view_cart` | *(none)* | `cart` (restaurant, items[], subtotal, delivery_fee, total, eta_minutes, budget_status, warnings[]) | Scoped strictly to bearer-token user. |
| 5 | `preview_order` | `delivery_address?` | `confirmation_id`, `expires_at`, `cart_snapshot`, `subtotal`, `delivery_fee`, `total_amount`, `eta_minutes`, `requires_high_value_confirm`, `budget_warning?` | Revalidates open restaurant, diet, allergens, budget; rejects empty cart; generates single-use expiring `confirmation_id`. |
| 6 | `place_order` | `confirmation_id`, `confirm_high_value=false` | `order_id`, `status`, `total_amount`, `eta_minutes`, `restaurant_name`, `items[]`, `placed_at` | Verifies confirmation ownership, expiry, unused state, cart hash integrity, restaurant open status, diet/allergens, and `total > 2000` double confirmation atomically. |
| 7 | `track_order` | `order_id` | `order_id`, `status`, `status_history[]`, `eta_minutes`, `restaurant_name`, `items[]`, `can_cancel` | Verifies order ownership; returns deterministic status. |
| 8 | `cancel_order` | `order_id`, `reason?` | `order_id`, `status`, `cancelled_at`, `message` | Verifies order ownership; allows cancellation only for `PLACED` / `ACCEPTED`. |

---

## 6. Security & Confirmation Workflow

```mermaid
sequenceDiagram
    participant U as User
    participant G as Genie Agent
    participant M as MCP Server (/mcp)
    participant A as Commerce API + Safety Service
    participant DB as PostgreSQL

    U->>G: "Order 10 paneer biryanis"
    G->>M: add_to_cart(dish_id, qty=10)
    M->>A: POST /api/cart/items (Bearer JWT)
    A->>A: Validate open, diet, allergens
    A->>DB: Save cart & increment cart.version
    A-->>M: Cart (total > 2000)
    M-->>G: Cart response + high_value warning
    G->>M: preview_order()
    M->>A: POST /api/orders/preview
    A->>A: Revalidate open, diet, allergens, budget
    A->>DB: Insert order_confirmations (hash, TTL, requires_high_value_confirm=true)
    A-->>M: confirmation_id + preview
    M-->>G: Preview
    G-->>U: Show cart preview & ask explicit confirmation (extra warning > ₹2,000)
    U->>G: "Yes, confirm placing this order"
    G->>M: place_order(confirmation_id, confirm_high_value=true)
    M->>A: POST /api/orders
    A->>DB: BEGIN; lock confirmation & restaurant
    A->>A: Verify owner, unused, not expired, cart_hash == current, open, diet, allergens, high_value_confirmed
    A->>DB: Insert order & order_items, mark confirmation used_at, clear cart; COMMIT
    A-->>M: Order created (PLACED)
    M-->>G: Order confirmation
    G-->>U: Order placed receipt
```

---

## 7. Development Phase Checklist

- [x] **Phase 1:** Inspect dataset & workspace, validate data integrity, produce architecture, DB schema, API plan, MCP tool schema plan, `.env.example`, and `ARCHITECTURE.md`.
- [x] **Phase 2:** Set up PostgreSQL schema, SQLAlchemy models, Alembic migrations, dataset seeder (preserving exact IDs), auth (register/login/JWT), profile CRUD, and `POST /api/eval/token`. Run auth & isolation tests.
- [x] **Phase 3:** Implement Commerce APIs (search/filter, menu, deterministic ETA, cart, order preview/confirmation, atomic placement, lifecycle simulator, track/cancel) + `safety_service.py`. Run API & order tests.
- [x] **Phase 4:** Implement Twiggy MCP Server using official MCP Python SDK (Streamable HTTP `/mcp`, bearer auth, 8 typed tools). Verify with MCP client & Inspector.
- [x] **Phase 5:** Implement Genie AI Web Agent connected strictly to `/mcp` (multi-turn memory, tool selection, clarifying questions, preview + explicit confirmation, SSE streaming, tool trace).
- [x] **Phase 6:** Harden and verify all M5 security & AI safety guardrails (peanut/dairy traps, veg/jain traps, > ₹2,000 re-confirmation, prompt injections, missing allergen fail-closed, cart mutation invalidation, concurrency).
- [x] **Phase 7:** Build React + Vite + TS + Tailwind frontend covering all 8 required views + G1–G3 enhancements.
- [x] **Phase 8:** Implement `evaluations/run_evals.py` (>= 25 intents), finalize `README.md`, deployment configs, and run full verification suite.

