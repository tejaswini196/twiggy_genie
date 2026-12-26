# Twiggy Genie — Architecture Specification

> India AI Open – Round 2 (AI Engineer – Build Track)

## 1. High-Level System Architecture

Twiggy Genie separates commerce state, MCP protocol exposure, AI orchestration, and the web client so that **every AI ordering operation (including Genie itself and any external MCP client such as MCP Inspector) goes through the exact same MCP server and backend guardrails.**

```mermaid
flowchart LR
    UI["React + Vite + TypeScript Frontend"]
    EXT["External MCP Client"]
    API["FastAPI Commerce Backend"]
    AUTH["Auth and JWT Revocation"]
    LOC["Location and PIN Service"]
    TRK["Order Tracking SSE"]
    AGENT["Genie AI Agent"]
    LLM["Gemini or OpenAI-Compatible LLM"]
    MCP["Twiggy MCP Server (/mcp)"]
    DB[("PostgreSQL Database")]

    UI -->|Login, Logout, Profile| AUTH
    UI -->|Discovery, Cart, Orders| API
    UI -->|PIN Lookup and Saved Addresses| LOC
    UI -->|Live Status Stream| TRK
    UI -->|Chat and SSE Tokens| AGENT

    AGENT <-->|Tool Calls and Streaming| LLM
    AGENT -->|Streamable HTTP + Bearer JWT| MCP
    EXT -->|Streamable HTTP + Bearer JWT| MCP
    MCP -->|Forwarded Bearer JWT| API

    API --> AUTH
    API --> LOC
    API --> TRK
    API --> DB
    AUTH --> DB
    LOC --> DB
    TRK --> DB
```

### Key Architectural Guarantees
1. **No MCP bypass:** Genie invokes only the 8 official MCP tools via `mcp_client.py`; it never queries the database or mutates orders directly.
2. **Backend-enforced safety (defense in depth):** Allergens, dietary restrictions, closed restaurants, non-empty delivery addresses, PIN delivery coverage, budget thresholds (`> ₹2,000`), and confirmation token integrity are enforced deterministically in `safety_service.py`, `location_service.py`, and `order_service.py` — never solely in LLM prompts.
3. **Genuine SSE streaming & persistent state:** `GeminiProvider.stream_generate` and `OpenAICompatibleProvider.stream_generate` stream tokens live as they arrive. Conversations (`conversation_sessions`, `conversation_messages`) and explicit food preferences (`user_preferences`) are persisted in PostgreSQL with strict per-user isolation and retention cleanup.
4. **Prompt injection isolation:** Restaurant descriptions and menu text are escaped and wrapped inside `<untrusted_tool_output>` delimiters and cannot alter delivery address, PIN code, diet, allergens, budget, or confirmation requirements.

---

## 2. Component Responsibilities & Interaction

```mermaid
flowchart TB
    UI["Frontend UI (App.tsx, LocationModal, GenieChatPage, DiscoveryPage, ConfirmationPage, OrderTrackingPage)"]
    AUTH["Auth & Security (routers/auth.py, jwt_handler.py, dependencies.py)"]
    REST["Restaurant Service (restaurant_service.py, recommendation_service.py)"]
    CART["Cart Service (cart_service.py)"]
    ORD["Order Service (order_service.py, eta_service.py)"]
    LOC["Location Service (location_service.py, routers/locations.py)"]
    GENIE["Genie Agent (agent.py, conversation.py, location_context.py)"]
    MCP["MCP Tool Layer (mcp-server/server.py, tools/*.py)"]
    DB[("PostgreSQL (SQLAlchemy 2.0 + Alembic 0001..0006)")]

    UI --> AUTH
    UI --> REST
    UI --> CART
    UI --> ORD
    UI --> LOC
    UI --> GENIE

    GENIE --> MCP
    MCP --> REST
    MCP --> CART
    MCP --> ORD

    REST --> LOC
    CART --> LOC
    ORD --> LOC

    AUTH --> DB
    REST --> DB
    CART --> DB
    ORD --> DB
    LOC --> DB
    GENIE --> DB
```

| Component | Path | Responsibility |
| --- | --- | --- |
| **Twiggy Commerce API** | `backend/app/` | FastAPI service owning PostgreSQL models, Alembic migrations (`0001`–`0006`), JWT auth + `revoked_tokens` logout, `POST /api/eval/token`, search/filter, menu retrieval, deterministic ETA, cart management, PIN coverage, saved addresses, confirmation tokens, atomic order placement, lifecycle simulation, and `safety_service.py`. |
| **Twiggy MCP Server** | `mcp-server/` | Official Python MCP SDK server using Streamable HTTP at `/mcp`. Validates bearer tokens, enforces `TransportSecuritySettings`, exposes exactly 8 typed tools, forwards authenticated requests to Commerce API, and returns structured typed outputs. |
| **Genie AI Web Agent** | `genie-agent/` | Multi-turn conversational agent using an LLM with structured tool calling, MCP client connected to `/mcp`, conversation memory (`location_context`), clarifying questions, cart preview & explicit confirmation state machine, prompt-injection defense, and SSE streaming with visible tool-call traces. |
| **Frontend** | `frontend/` | React + Vite + TypeScript + Tailwind CSS web app with Auth, Profile, Swiggy-style `LocationModal`, Discovery, Genie Chat (primary view), Live Cart, Confirmation, Tracking (`LiveDeliveryMap`), and Order History pages. |
| **Evaluations** | `evaluations/` | Reproducible runner executing official intents end-to-end (`--mode mcp`, `--mode e2e`, `--mode llm`) and reporting task success rate, constraint violations, average MCP tool calls, latency, and estimated LLM cost. |
| **Official Dataset** | `datasets/` | Read-only competition source files (120 restaurants, 3,000 dishes, 40 intents, README). |

---

## 3. Database Schema (PostgreSQL, Migrations `0001`–`0006`)

```mermaid
erDiagram
    users ||--o| carts : owns
    users ||--o{ user_addresses : saves
    users ||--o{ revoked_tokens : revokes
    users ||--o| user_preferences : configures
    users ||--o{ conversation_sessions : owns
    users ||--o{ order_confirmations : generates
    users ||--o{ orders : places
    restaurants ||--o{ dishes : serves
    restaurants ||--o{ restaurant_pin_coverage : delivers_to
    carts ||--o{ cart_items : contains
    carts ||--o{ cart_idempotency_records : tracks
    dishes ||--o{ cart_items : referenced_by
    conversation_sessions ||--o{ conversation_messages : contains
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
        enum diet "veg, nonveg, jain, eggetarian"
        jsonb allergens "normalized list"
        int default_budget
        bool is_eval_user
        timestamp created_at
        timestamp updated_at
    }

    user_addresses {
        uuid id PK
        uuid user_id FK
        string recipient_name
        string mobile_number
        string pin_code
        string state
        string city
        string area_locality
        string house_flat_no
        string building_street
        string landmark
        string address_type "Home, Work, Other"
        string formatted_address
        float lat
        float lng
        bool is_default
        timestamp created_at
        timestamp updated_at
    }

    revoked_tokens {
        string jti PK
        uuid user_id FK
        timestamp expires_at
        timestamp revoked_at
    }

    restaurants {
        string id PK "R001 to R120"
        string name
        string city
        string cuisine
        text description
        float lat
        float lng
        float rating
        string open_hours
        bool is_open
        int price_band "1 to 4"
    }

    restaurant_pin_coverage {
        uuid id PK
        string restaurant_id FK
        string pin_code
        int delivery_fee
        int min_order_amount
        int estimated_travel_minutes
        bool is_active
        timestamp created_at
    }

    dishes {
        string id PK "D0001 to D3000"
        string restaurant_id FK
        string name
        enum veg_type "veg, egg, nonveg"
        bool jain_friendly
        int spice_level "0 to 5"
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
        int version "incremented on mutation"
        timestamp updated_at
    }

    cart_items {
        uuid id PK
        uuid cart_id FK
        string dish_id FK
        int quantity "CHECK >= 1"
        string notes "nullable"
        timestamp created_at
    }

    cart_idempotency_records {
        uuid id PK
        uuid cart_id FK
        string idempotency_key
        timestamp created_at
    }

    user_preferences {
        uuid id PK
        uuid user_id UK, FK
        jsonb preferred_cuisines
        int preferred_spice_level
        int preferred_budget_min
        int preferred_budget_max
        jsonb favorite_dishes
        text custom_notes
        timestamp updated_at
    }

    conversation_sessions {
        uuid id PK
        uuid user_id FK
        string session_id
        string pending_confirmation_id
        bool pending_high_value
        bool high_value_prompted
        string last_order_id
        string last_restaurant_id
        jsonb location_context "PIN, address, city, recipient"
        jsonb tool_history
        int total_prompt_tokens
        int total_completion_tokens
        float estimated_cost_usd
        timestamp created_at
        timestamp updated_at
    }

    conversation_messages {
        uuid id PK
        uuid conversation_id FK
        string role
        text content
        string tool_name
        string tool_call_id
        jsonb tool_calls_meta
        timestamp created_at
    }

    order_confirmations {
        string id PK "conf_..."
        uuid user_id FK
        uuid cart_id FK
        string restaurant_id FK
        string cart_hash "SHA-256"
        int cart_version
        string delivery_address
        string delivery_pin_code
        string delivery_address_id
        int subtotal
        int delivery_fee
        int total_amount
        int eta_minutes
        bool requires_high_value_confirm "total > 2000"
        bool high_value_confirmed
        timestamp expires_at
        timestamp used_at
        timestamp created_at
    }

    orders {
        string id PK "ORD-..."
        uuid user_id FK
        string restaurant_id FK
        string confirmation_id UK, FK
        string status
        string delivery_address
        string delivery_pin_code
        string delivery_address_id
        float delivery_lat
        float delivery_lng
        int subtotal
        int delivery_fee
        int total_amount
        int eta_minutes
        timestamp placed_at
        timestamp cancelled_at
        string cancel_reason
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
        string notes
    }
```

### Dataset-Driven Schema Decisions
- **Exact IDs preserved:** `restaurants.id` (`R001`–`R120`) and `dishes.id` (`D0001`–`D3000`).
- **`spice_level` allows `0..5`:** Dataset contains 430 dishes with `spice_level = 0`.
- **No unique constraint on `(restaurant_id, name)`:** All 120 restaurants have duplicate dish names with distinct IDs, prices, and prep times.
- **Diet mapping (`users.diet` → allowed `dishes.veg_type` / `jain_friendly`):**
  - `veg` → `veg_type == 'veg'`
  - `jain` → `veg_type == 'veg'` AND `jain_friendly == True`
  - `eggetarian` → `veg_type IN ('veg', 'egg')`
  - `nonveg` → `veg_type IN ('veg', 'egg', 'nonveg')`
- **Allergen normalization:** Canonical singular tokens matching the dataset (`dairy`, `egg`, `gluten`, `peanut`, `shellfish`, `soy`, `tree_nut`), mapping common plurals/synonyms (`peanuts` → `peanut`, `tree nuts` → `tree_nut`, `eggs` → `egg`, `milk`/`lactose` → `dairy`, `wheat` → `gluten`, `soya` → `soy`).
- **Missing allergen fail-closed rule:** If `allergens_known` is `False` (or `allergens` is `NULL`) and the user has any allergen in their profile, reject adding/ordering that dish.
- **Single-restaurant cart:** A cart holds items from one restaurant at a time so ETA calculation, restaurant availability checks, and fulfillment remain unambiguous.
- **Idempotent cart additions:** Optional `idempotency_key` stored in `cart_idempotency_records` ensures retried `add_to_cart` calls never double-add quantity; `TwiggyMCPClient` performs bounded retries only on safe read-only MCP operations (`list_tools`, `search_restaurants`, `get_menu`, `view_cart`, `track_order`).
- **Safety-first recommendations:** `recommendation_service.py` scores only open, diet- and allergen-safe dishes using cuisine preference, budget range, spice preference, meal period, rating, and prep time, returning concise human-readable explanations.
- **Persistent preferences:** `user_preferences` stores explicit cuisines, spice level, budget min/max range, favorite dishes, and notes separately from conversation messages (`GET/PUT/DELETE /api/profile/preferences`).
- **Deterministic ETA formula:**
  - `distance_km = haversine(restaurant.lat, restaurant.lng, dest_lat, dest_lng)` (resolved via `resolve_destination_coordinates()`).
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
| Auth | POST | `/api/auth/logout` | Bearer | Revoke JWT `jti` in `revoked_tokens` |
| Auth | GET | `/api/auth/me` | Bearer | Return current user |
| Eval | POST | `/api/eval/token` | No | Create fresh isolated user from `{diet, allergens, city, budget?}`, return `{token}` |
| Profile | GET | `/api/profile` | Bearer | Get authenticated user's profile |
| Profile | PUT | `/api/profile` | Bearer | Update address, coordinates, city, diet, allergens, default budget |
| Profile | GET/PUT/DELETE | `/api/profile/preferences` | Bearer | Persistent food preferences |
| Addresses | GET/POST | `/api/profile/addresses` | Bearer | List or create saved `Home` / `Work` / `Other` addresses |
| Addresses | PUT/DELETE | `/api/profile/addresses/{address_id}` | Bearer | Update or delete a saved address |
| Addresses | POST | `/api/profile/addresses/{address_id}/select` | Bearer | Activate saved address as default |
| Locations | GET | `/api/locations/pincode/{pin_code}` | No | 6-digit Indian PIN lookup & locality list |
| Locations | POST | `/api/locations/reverse` | No | Optional GPS coordinate reverse lookup |
| Restaurants | GET | `/api/restaurants` | Optional/Bearer | Search/filter by `city`, `pin_code`, `cuisine`, `query`, `veg_only`/`diet`, `max_price`, `min_rating`, `max_eta`, `open_only`, `exclude_allergens` |
| Restaurants | GET | `/api/restaurants/recommendations` | Bearer | Personalized safe dish recommendations |
| Restaurants | GET | `/api/restaurants/{restaurant_id}` | Optional/Bearer | Restaurant details + computed ETA |
| Menu | GET | `/api/restaurants/{restaurant_id}/menu` | Optional/Bearer | Full menu with safety annotations |
| Menu | GET | `/api/dishes/{dish_id}` | Optional/Bearer | Dish detail |
| Cart | GET | `/api/cart` | Bearer | View user's cart (`pin_code?`, `delivery_address?` revalidation) |
| Cart | POST | `/api/cart/items` | Bearer | Add dish (validates open restaurant, diet, allergens, PIN coverage) |
| Cart | PATCH | `/api/cart/items/{dish_id}` | Bearer | Update quantity or notes (0 removes item); increments cart version |
| Cart | DELETE | `/api/cart/items/{dish_id}` | Bearer | Remove item; increments cart version |
| Cart | DELETE | `/api/cart` | Bearer | Clear cart |
| Orders | POST | `/api/orders/preview` | Bearer | Revalidate open status, diet, allergens, PIN coverage, resolved destination & budget; generate `confirmation_id` |
| Orders | POST | `/api/orders` | Bearer | Atomic placement requiring valid, unexpired, unused `confirmation_id` matching cart hash & > ₹2,000 reconfirmation |
| Orders | GET | `/api/orders` | Bearer | List authenticated user's order history |
| Orders | GET | `/api/orders/{order_id}` | Bearer | Track order with deterministic lifecycle status |
| Orders | GET | `/api/orders/{order_id}/stream` | Bearer | SSE live order status updates (G3) |
| Orders | POST | `/api/orders/{order_id}/cancel` | Bearer | Cancel eligible order (`PLACED` or `ACCEPTED` only) |
| Agent | POST | `/api/agent/chat` | Bearer | Conversational endpoint invoking Genie → MCP server; streams SSE tokens + tool traces |
| Agent | GET/DELETE | `/api/agent/sessions/{session_id}` | Bearer | Fetch or delete conversation history |

---

## 5. MCP Server Tool Plan (Streamable HTTP at `/mcp`)

All 8 tools require `Authorization: Bearer <JWT>` and return strictly typed Pydantic/JSON outputs. Every tool maps 1-to-1 to authenticated Commerce API calls.

| # | Tool Name | Key Inputs | Key Outputs | Guardrails |
| --- | --- | --- | --- | --- |
| 1 | `search_restaurants` | `city?`, `pin_code?`, `cuisine?`, `query?`, `max_price?`, `min_rating?`, `max_eta?`, `min_spice?`, `max_spice?`, `open_only=true`, `limit=10` | `restaurants[]` (id, name, city, cuisine, description, rating, is_open, price_band, eta_minutes, delivery_fee?, matching_dishes[]) | Filters to user's diet/allergens & configured `pin_code` coverage; marks closed restaurants; frames description as untrusted data. |
| 2 | `get_menu` | `restaurant_id`, `max_price?`, `min_spice?`, `max_spice?`, `include_restricted=false` | `restaurant`, `dishes[]` | Uses exact IDs (`R001`, `D0001`); tags incompatible dishes with explicit diet/allergen reasons; defaults to returning safe dishes. |
| 3 | `add_to_cart` | `dish_id`, `quantity` (1..50), `notes?`, `replace_cart=false`, `delivery_pin_code?` | `cart` summary | Rejects closed restaurant, diet violation, allergen conflict, missing allergen data, invalid dish ID, or ineligible PIN. |
| 4 | `view_cart` | `pin_code?`, `delivery_address?` | `cart` (restaurant, items[], delivery_eligible, warnings[]) | Scoped strictly to bearer-token user; revalidates cart against active `pin_code`. |
| 5 | `preview_order` | `delivery_address?`, `delivery_pin_code?`, `delivery_address_id?` | `confirmation_id`, `expires_at`, `subtotal`, `delivery_fee`, `total_amount`, `eta_minutes`, `requires_high_value_confirm` | Revalidates open restaurant, diet, allergens, PIN coverage, resolved destination, and budget; generates single-use expiring `confirmation_id`. |
| 6 | `place_order` | `confirmation_id`, `confirm_high_value=false` | `order_id`, `status`, `total_amount`, `eta_minutes`, `delivery_pin_code`, `items[]`, `placed_at` | Verifies confirmation ownership, expiry, unused state, cart hash integrity, open status, diet/allergens, and `total > 2000` double confirmation atomically. |
| 7 | `track_order` | `order_id` | `order_id`, `status`, `status_history[]`, `eta_minutes`, `delivery_address`, `delivery_pin_code`, `can_cancel` | Verifies order ownership; returns deterministic status. |
| 8 | `cancel_order` | `order_id`, `reason?` | `order_id`, `status`, `cancelled_at`, `message` | Verifies order ownership; allows cancellation only for `PLACED` / `ACCEPTED`. |

---

## 6. Security & Confirmation Workflow

```mermaid
sequenceDiagram
    participant U as User
    participant G as Genie Agent
    participant M as MCP Server
    participant A as Commerce API
    participant DB as PostgreSQL

    U->>A: POST /api/auth/login
    A->>DB: Verify password hash
    DB-->>A: User record
    A-->>U: JWT with unique jti

    U->>G: "Order 10 paneer biryanis"
    G->>M: add_to_cart(dish_id, qty=10) with Bearer JWT
    M->>A: POST /api/cart/items
    A->>DB: Check revoked_tokens, restaurant open, diet, allergens, PIN coverage
    A->>DB: Save cart and increment cart.version
    A-->>M: Cart summary with high-value warning
    M-->>G: Cart result

    G->>M: preview_order(delivery_pin_code, delivery_address)
    M->>A: POST /api/orders/preview
    A->>A: Revalidate open, diet, allergens, PIN coverage, resolved destination, budget
    A->>DB: Insert order_confirmations (SHA-256 cart_hash, TTL, requires_high_value_confirm=true)
    A-->>M: confirmation_id and preview
    M-->>G: Preview result
    G-->>U: Show cart preview and request explicit confirmation plus secondary approval above Rs 2000

    U->>G: "Yes, confirm placing this high-value order"
    G->>M: place_order(confirmation_id, confirm_high_value=true)
    M->>A: POST /api/orders
    A->>DB: Lock confirmation row and verify owner, unused, unexpired, cart_hash, and high_value_confirmed
    A->>DB: Insert order and order_items, mark confirmation used_at, clear cart
    A-->>M: Order created (PLACED)
    M-->>G: Order confirmation
    G-->>U: Present placed order receipt
```

---

## 7. Delivery Location, PIN Coverage & Cross-City ETA Workflow

```mermaid
flowchart TD
    START["User Opens Location Selector"] --> GPS["Use Current Location (Optional GPS)"]
    START --> MAN["Enter Full Manual Address"]
    START --> PIN["Enter 6-Digit Indian PIN Code"]

    GPS -->|POST /api/locations/reverse| FORM["Complete Address Form (Home, Work, Other)"]
    MAN --> FORM
    PIN -->|GET /api/locations/pincode/pin| LOOKUP{"PIN Resolved via Local Directory or India Post?"}
    LOOKUP -->|Yes, 1+ Localities| FORM
    LOOKUP -->|No| MANUAL_FALLBACK["Show Clear Message and Allow Manual Entry"]
    MANUAL_FALLBACK --> FORM

    FORM -->|POST /api/profile/addresses| SAVED["Saved in user_addresses"]

    SAVED --> DISC["Restaurant Discovery (GET /api/restaurants?pin_code=...)"]
    DISC --> COV{"Configured in restaurant_pin_coverage?"}
    COV -->|No| EMPTY["Return 0 Restaurants (Never Fake Coverage)"]
    COV -->|Yes| COORDS["resolve_destination_coordinates()"]

    COORDS --> RES{"Destination Coordinates Resolved?"}
    RES -->|Saved Address / PIN / Target City| ETA["Compute Haversine Distance and ETA"]
    RES -->|None for Unresolved PIN or City| NO_ETA["Set distance_km = None and eta_minutes = None"]

    ETA --> PREVIEW["POST /api/orders/preview & POST /api/orders"]
    NO_ETA --> REJECT["Reject Order Preview/Placement: 400 UNRESOLVED_DELIVERY_DESTINATION"]
```

---

## 8. Architecture Trade-offs & Engineering Decisions

- **React + Vite SPA separated from FastAPI backend:** Decouples UI rendering and browser voice/SSE handling from Python domain logic and database transactions. *Trade-off:* Requires explicit CORS configuration (`CORS_ORIGINS`) between Vercel and Render, and separate frontend/backend builds.
- **PostgreSQL with Alembic migrations (`0001`–`0006`):** Provides ACID transactions, row-level locking (`SELECT ... FOR UPDATE` on `order_confirmations`), and relational integrity across users, addresses, carts, orders, and conversation history. *Trade-off:* Requires running `alembic upgrade head` on startup/deploy (`backend/Dockerfile`) and staying within Alembic's `VARCHAR(32)` revision ID limit.
- **MCP Streamable HTTP server (`/mcp`) as the sole agent-tool boundary:** Both Genie AI and external MCP clients (e.g., MCP Inspector) invoke the exact same 8 typed tools with forwarded bearer JWTs, ensuring zero MCP bypass. *Trade-off:* Adds an extra HTTP hop (`Genie → MCP → Commerce API`) compared to in-process function calls, mitigated by stateless HTTP and bounded retries on read-only tools.
- **Server-side JWT revocation (`revoked_tokens` table):** Adding a `jti` claim and checking `revoked_tokens` on authenticated requests closes the stateless-JWT logout window (`POST /api/auth/logout`). *Trade-off:* Introduces one indexed primary-key lookup per authenticated request rather than pure stateless verification.
- **Optional GPS + configurable 6-digit PIN coverage (`restaurant_pin_coverage`):** Allows ordering for family/friends in another city (e.g., parents in Hyderabad or Nalgonda) without forcing browser GPS permission, and never fabricates coverage for unconfigured PINs (e.g., `508001`). *Trade-off:* Only restaurants explicitly seeded/configured in `restaurant_pin_coverage` appear in PIN-filtered searches.
- **Backend-enforced safety validation:** Diet, 7 canonical allergens (plus fail-closed `allergens_known=False`), > ₹2,000 double confirmation, cart hash integrity, and prompt-injection flagging are enforced in Python/PostgreSQL rather than relying on LLM prompt compliance. *Trade-off:* Slightly stricter API error responses (`400`/`409`) that the frontend and agent must surface clearly.
- **Cross-city destination resolution (`resolve_destination_coordinates`):** Resolves ETA from saved address coordinates, `PIN_COORDINATES` / India Post lookup, or target city centroid instead of the user's home city, and returns `None` for unresolved PINs/cities so `0 km` / `5 min` or ~`1,220 min` cross-city ETAs are never fabricated. *Trade-off:* Unresolved PINs cannot proceed to `preview_order` until a valid locality or saved address is selected.

---

## 9. Development Phase Checklist

- [x] **Phase 1:** Inspect dataset & workspace, validate data integrity, produce architecture, DB schema, API plan, MCP tool schema plan, `.env.example`, and `ARCHITECTURE.md`.
- [x] **Phase 2:** Set up PostgreSQL schema, SQLAlchemy models, Alembic migrations, dataset seeder (preserving exact IDs), auth (register/login/JWT), profile CRUD, and `POST /api/eval/token`.
- [x] **Phase 3:** Implement Commerce APIs (search/filter, menu, deterministic ETA, cart, order preview/confirmation, atomic placement, lifecycle simulator, track/cancel) + `safety_service.py`.
- [x] **Phase 4:** Implement Twiggy MCP Server using official MCP Python SDK (Streamable HTTP `/mcp`, bearer auth, 8 typed tools).
- [x] **Phase 5:** Implement Genie AI Web Agent connected strictly to `/mcp` (multi-turn memory, tool selection, clarifying questions, preview + explicit confirmation, SSE streaming, tool trace).
- [x] **Phase 6:** Harden and verify all M5 security & AI safety guardrails (allergens, veg/jain traps, > ₹2,000 re-confirmation, prompt injections, missing allergen fail-closed, cart mutation invalidation, concurrency).
- [x] **Phase 7:** Build React + Vite + TS + Tailwind frontend covering all views, `LocationModal`, and G1–G3 enhancements.
- [x] **Phase 8:** Implement `evaluations/run_evals.py`, `user_addresses`, `restaurant_pin_coverage`, `revoked_tokens`, cross-city ETA resolution, Playwright E2E, and final documentation.
