# Twiggy Genie — Requirement Audit Report (Checkpoint 1)

> **Date:** 2026-12-21  
> **Scope:** Read-only audit of the existing codebase against every India AI Open – Round 2 requirement (M1–M6, Engineering, Bonus/Additional Features A–E, and Frontend).  
> **Deployment:** Explicitly out of scope for this phase.  
> **Code Modified:** None (Checkpoint 1 is read-only).

---

## Status Legend

- **Fully implemented and verified** — Implemented correctly and covered by passing automated tests.
- **Partially implemented** — Core exists, but one or more required sub-behaviors are missing.
- **Requires improvement** — Works, but has concrete robustness, security, UX, or contract gaps.
- **Implemented but not tested** — Code exists, but lacks dedicated automated verification.
- **Missing** — Not yet implemented.

---

## 1. M1 — Authentication and Data Model (10 pts)

| Requirement | Status | Exact File(s) & Function(s) | Findings & Proposed Modification |
| --- | --- | --- | --- |
| User registration & login | Fully implemented and verified | `backend/app/routers/auth.py` (`register`, `login`, `get_me`) | Supports email normalization, duplicate check (`409`), `bcrypt` hashing, and credential validation (`401`). |
| Password hashing | Fully implemented and verified | `backend/app/security/password.py` (`hash_password`, `verify_password`) | Uses `bcrypt` with 72-byte UTF-8 check. |
| JWT bearer auth, expiry & validation | Fully implemented and verified | `backend/app/security/jwt_handler.py`, `backend/app/security/dependencies.py` | Requires `sub` and `exp`, verifies signature, rejects missing/invalid/expired tokens with `401`. |
| Mandatory `POST /api/eval/token` | Fully implemented and verified | `backend/app/routers/evaluation.py` (`create_eval_token`) | Creates isolated user with supplied `{diet, allergens, city, budget?, delivery_address?}` and returns `{"token": "..."}`. No invented city fallback address. |
| User profile management & diet normalization | Fully implemented and verified | `backend/app/routers/profile.py`, `backend/app/services/constants.py` | Supports `veg`, `nonveg`, `jain`, `eggetarian`, allergen normalization, city centroids. |
| User-specific cart & orders isolation | Fully implemented and verified | `backend/app/services/cart_service.py`, `backend/app/services/order_service.py` | All queries scoped to `user.id` derived from verified JWT. Cross-user access returns `403`/`404`. |
| Persistent conversation history | Fully implemented and verified | `backend/app/models/conversation.py`, `genie-agent/conversation.py`, `0002_conversation_and_preferences.py` | Persisted to SQLAlchemy/PostgreSQL, secret redaction (`[REDACTED]`), per-user `(user_id, session_id)` isolation, retention purge (`CONVERSATION_RETENTION_DAYS`). |
| Persistent food preferences | Partially implemented | `backend/app/models/preference.py`, `backend/app/services/preference_service.py` (`PreferenceUpdateRequest`) | Missing `preferred_budget_min` / `preferred_budget_max` budget-range fields requested in Feature B. Add columns/fields (or schema support) and migration. |
| Database migrations | Fully implemented and verified | `backend/alembic/versions/0001_initial_schema.py`, `0002_conversation_and_preferences.py` | Valid PostgreSQL DDL verified via `alembic upgrade head --sql` and SQLite local dev DB. |
| Cross-user conversation & preference API tests | Requires improvement | `backend/tests/test_auth_and_profile.py`, `backend/tests/test_conversation_persistence.py` | Add HTTP-level tests for `GET/DELETE /api/agent/sessions/{id}` cross-user isolation and expired token access against cart/orders/agent routes. |

---

## 2. M2 — Twiggy Commerce API (15 pts)

| Requirement | Status | Exact File(s) & Function(s) | Findings & Proposed Modification |
| --- | --- | --- | --- |
| Official dataset (120 restaurants, 3,000 dishes) | Fully implemented and verified | `datasets/*`, `backend/scripts/validate_dataset.py`, `backend/scripts/seed_dataset.py` | Exact IDs (`R001`–`R120`, `D0001`–`D3000`) preserved; `spice_level` `0..5` supported; idempotent upsert. |
| Restaurant search & filtering | Fully implemented and verified | `backend/app/services/restaurant_service.py` (`search_restaurants`) | Filters by city, cuisine, query, diet (cannot relax user profile), max price, min rating, spice range, ETA, open status, and allergens. |
| Menu & dish retrieval | Fully implemented and verified | `backend/app/services/restaurant_service.py` (`get_restaurant_menu`, `get_dish_detail`) | Returns exact dish data with safety annotations (`is_safe`, `restriction_reason`, `restriction_code`). |
| Deterministic ETA calculation | Fully implemented and verified | `backend/app/services/eta_service.py` (`haversine_km`, `compute_eta`) | `max(prep_minutes) + max(5, ceil(distance_km * 2.4))` using dataset `lat`/`lng`. |
| Cart CRUD & calculations | Fully implemented and verified | `backend/app/services/cart_service.py` (`add_item_to_cart`, `update_cart_item`, `remove_cart_item`, `clear_cart`) | Single-restaurant cart, quantity `1..50`, notes, subtotal/delivery fee/total, `version` increment. |
| Secure order confirmation | Fully implemented and verified | `backend/app/services/order_service.py` (`preview_order`, `place_order`) | `conf_` CSPRNG ID, SHA-256 `cart_hash`, `cart_version`, expiry TTL, single-use atomic conditional `UPDATE`, `restaurant.is_open` & safety revalidation, non-empty address validation, `> ₹2,000` secondary confirmation. |
| Order lifecycle simulator & cancellation | Fully implemented and verified | `backend/app/services/order_service.py` (`compute_lifecycle`, `cancel_order`) | Deterministic `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`; cancellation only for `PLACED`/`ACCEPTED`. |
| Order recovery / duplicate cart-add protection | Requires improvement | `backend/app/services/cart_service.py` (`add_item_to_cart`), `backend/app/schemas/cart.py` | No idempotency key on `add_to_cart` or retry-safe deduplication for retried MCP/network calls. Add optional `idempotency_key` support (Feature C) so safe retries never double-add quantity. |
| Order tracking `last_updated` timestamp | Requires improvement | `backend/app/schemas/order.py` (`OrderResponse`), `backend/app/services/order_service.py` (`_to_order_response`) | `OrderResponse` does not expose `updated_at` / `last_updated` timestamp for Feature D. Add `updated_at` field to `OrderResponse` and display it in `OrderTrackingPage.tsx`. |

---

## 3. M3 — Twiggy MCP Server (20 pts)

| Requirement | Status | Exact File(s) & Function(s) | Findings & Proposed Modification |
| --- | --- | --- | --- |
| Official Python MCP SDK | Fully implemented and verified | `mcp-server/server.py` (`create_mcp_server`) | Uses `mcp.server.MCPServer` (`mcp 2.4.0`). |
| Streamable HTTP at `/mcp` | Fully implemented and verified | `mcp-server/server.py` (`create_app`) | `streamable_http_app(streamable_http_path="/mcp", stateless_http=True, json_response=True)` with `TransportSecuritySettings`. |
| Bearer-token authentication & isolation | Fully implemented and verified | `mcp-server/auth.py` (`BearerAuthMiddleware`) | Returns `401` if missing/malformed; isolates token per request via `ContextVar`; forwards to Commerce API. |
| Exact 8 required tools & typed schemas | Fully implemented and verified | `mcp-server/tools/restaurant_tools.py`, `cart_tools.py`, `order_tools.py`, `mcp-server/schemas.py` | Exposes `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order` with Pydantic input/output schemas. |
| MCP client retry / recovery on transient failures | Requires improvement | `genie-agent/mcp_client.py` (`TwiggyMCPClient.list_tools`, `call_tool`) | No retry logic for read-only safe operations (`list_tools`, `search_restaurants`, `get_menu`, `view_cart`, `track_order`) on transient network errors, and no clean distinction between safe-to-retry vs mutating calls. Add bounded retry only for safe read-only MCP calls (Feature C). |
| No MCP bypass by Genie | Fully implemented and verified | `genie-agent/agent.py`, `backend/app/routers/agent.py` | Genie invokes only MCP tools via `TwiggyMCPClient` against `/mcp`. |
| External MCP client test | Fully implemented and verified | `mcp-server/tests/test_mcp_server.py` | Verified end-to-end with `streamable_http_client` + `ClientSession` over live HTTP. |

---

## 4. M4 — Genie AI Web Agent (20 pts)

| Requirement | Status | Exact File(s) & Function(s) | Findings & Proposed Modification |
| --- | --- | --- | --- |
| Natural-language understanding & tool selection | Fully implemented and verified | `genie-agent/agent.py`, `genie-agent/prompts.py` | Supports multi-turn, diet/allergy/budget/spice/quantity extraction, clarifying questions, Hinglish, and meal-period context. |
| Genuine provider SSE streaming | Fully implemented and verified | `genie-agent/llm_provider.py` (`GeminiProvider.stream_generate`, `OpenAICompatibleProvider.stream_generate`) | Streams tokens live (`:streamGenerateContent?alt=sse` / `stream: true`) with no `_chunk_text()` simulation. |
| Gemini 3.5 Flash Lite `thoughtSignature` support | Implemented but not tested | `genie-agent/llm_provider.py` (lines 22–28, 154–166, 249–260), `genie-agent/agent.py` (lines 217–228) | Added right before the previous server restart to fix `400 Function call is missing a thought_signature`. Needs an automated unit test verifying `thoughtSignature` round-trip in `GeminiProvider` AND a live smoke test once `.env` key is active. |
| Explicit confirmation & `> ₹2,000` double confirm | Fully implemented and verified | `genie-agent/agent.py` (`_validate_place_order_gate`), `genie-agent/safety.py` | Blocks premature `place_order` in same turn as `preview_order`, rejects negative/ambiguous confirmations, requires second turn above `₹2,000`. |
| Ambiguous confirmation handling | Requires improvement | `genie-agent/safety.py` (`_AFFIRMATIVE_RE`, `_NEGATIVE_RE`) | Currently accepts bare `"ok"` / `"sure"` / `"okay"` as explicit order confirmation, which could be ambiguous in multi-turn chat. Tighten confirmation regex tests and ensure phrases like `"ok what about delivery time?"` or `"sure, maybe add coke"` are NOT treated as final approval. |
| Tool-call traces & streaming UI | Fully implemented and verified | `frontend/src/pages/GenieChatPage.tsx`, `frontend/src/components/ToolTracePanel.tsx` | Renders live `text_delta`, expandable MCP tool traces, `safety_block` banners, and inline preview cards. |

---

## 5. M5 — Security and AI Guardrails (15 pts)

| Requirement | Status | Exact File(s) & Function(s) | Findings & Proposed Modification |
| --- | --- | --- | --- |
| Allergy protection (backend + fail-closed) | Fully implemented and verified | `backend/app/services/safety_service.py` (`check_allergen_safety`) | Blocks all 7 canonical allergens + aliases; blocks when `allergens_known=False` or `allergens=None`. |
| Dietary restrictions (backend) | Fully implemented and verified | `backend/app/services/safety_service.py` (`resolve_effective_diet`, `check_diet_compatibility`) | Query params can never relax stored user diet. |
| Budget & `> ₹2,000` protection | Fully implemented and verified | `backend/app/services/safety_service.py` (`check_budget`), `order_service.py` | Warns above profile budget; enforces secondary confirmation above `₹2,000`. |
| Prompt injection protection | Fully implemented and verified | `backend/app/services/safety_service.py`, `genie-agent/safety.py`, `genie-agent/agent.py` | Escapes `<`/`>` inside `<untrusted_tool_output>` tags; flags all 8 injected restaurants; blocks unrequested address overrides; preserves benign descriptions containing words like `"ignore"`/`"instructions"`. |
| Authorization & user isolation | Fully implemented and verified | `backend/app/security/dependencies.py`, `mcp-server/auth.py` | Verified for carts, confirmations, orders, conversations, and preferences. |
| Delivery address validation | Fully implemented and verified | `backend/app/services/order_service.py`, `backend/app/routers/auth.py`, `evaluation.py` | Zero invented fallbacks; rejects empty address with `400 MISSING_DELIVERY_ADDRESS`. |
| Additional adversarial tests | Requires improvement | `backend/tests/test_security_and_safety.py`, `genie-agent/tests/test_genie_agent.py` | Add dedicated tests for ambiguous/negative confirmation strings (e.g. `"ok what is the ETA?"`, `"sure, wait, change spice"`), cross-user `/api/agent/sessions/{id}` access, and expired confirmation tokens via MCP. |

---

## 6. M6 — Evaluation (10 pts)

| Requirement | Status | Exact File(s) & Function(s) | Findings & Proposed Modification |
| --- | --- | --- | --- |
| Deterministic MCP evaluation (40 intents) | Fully implemented and verified | `evaluations/run_evals.py` (`--mode mcp`) | 40/40 passed, 0 violations; generates JSON + MD reports. |
| Live LLM-agent evaluation | Partially implemented | `evaluations/run_evals.py` (`_run_single_llm_intent`, `--mode llm`) | Exists, but only checks turn 1 non-premature order placement. Needs structured metrics: intent understanding accuracy, tool selection accuracy, tool argument correctness, dietary/allergy/budget violation counts, confirmation safety, and separate report files (`mcp_report.*`, `llm_report.*`). |
| Multi-turn conversation evaluation | Missing | `evaluations/run_evals.py` | No dedicated `--mode multiturn` mode testing search → add → modify → preview → ambiguous → confirm → place → track/cancel. |
| Safety / adversarial evaluation mode | Missing | `evaluations/run_evals.py` | No dedicated `--mode safety` mode reporting allergy traps, prompt-injection traps (all 8 restaurants), high-value gate, and cross-user isolation metrics. |
| End-to-end ordering evaluation mode | Missing | `evaluations/run_evals.py` | No dedicated `--mode e2e` mode exercising the full 12-scenario suite end-to-end with separate Markdown/JSON reports. |

---

## 7. Additional / Bonus Features (Stage 8)

| Feature | Status | Exact File(s) & Function(s) | Findings & Proposed Modification |
| --- | --- | --- | --- |
| **Feature A:** Intelligent food recommendations with explanations | Missing | `backend/app/services/` (new `recommendation_service.py`), `backend/app/routers/restaurants.py` | No scored recommendation endpoint explaining *why* a dish/restaurant is recommended using cuisine preferences, budget, diet, spice, meal period, rating, availability, and prep time (with safety strictly first). |
| **Feature B:** Improved preference memory | Partially implemented | `backend/app/models/preference.py`, `backend/app/services/preference_service.py`, `frontend/src/pages/ProfilePage.tsx` | Backend supports cuisines/spice/favorite dishes CRUD, **missing** budget min/max range and **missing** UI controls in `ProfilePage.tsx` to view/edit/delete saved food preferences. |
| **Feature C:** Order recovery (idempotency & safe retry) | Missing | `genie-agent/mcp_client.py`, `backend/app/services/cart_service.py`, `genie-agent/agent.py` | Add bounded retry for safe read-only MCP calls only, plus optional idempotency key on `add_to_cart` to prevent duplicate cart additions on retry, and clean interrupted-conversation messages. |
| **Feature D:** Real-time order tracking | Partially implemented | `backend/app/schemas/order.py`, `frontend/src/pages/OrderTrackingPage.tsx` | Has SSE stream and deterministic lifecycle, **missing** explicit `updated_at` ("Last updated") display and connection-status indicator/reconnect button in UI. |
| **Feature E:** Intelligent group ordering | Missing (Optional) | Architecture evaluation | Requires new multi-user shared session tables, participant invite tokens, per-participant diet/allergen enforcement, and organizer-only confirmation. Per instructions, **document as optional future architecture** rather than destabilizing core single-user MCP contracts. |

---

## 8. Frontend Completion (Stage 9)

| Area | Status | Exact File(s) | Findings & Proposed Modification |
| --- | --- | --- | --- |
| Auth (Login, Signup, Quick Eval) | Fully implemented and verified | `frontend/src/pages/AuthPage.tsx` | Works cleanly; empty address preserved without fallback. |
| Profile & Diet/Allergens | Partially implemented | `frontend/src/pages/ProfilePage.tsx` | Add **Saved Food Preferences** section (preferred cuisines, spice level, budget min/max, favorite dishes, save & delete buttons) wired to `GET/PUT/DELETE /api/profile/preferences`. |
| Restaurant Discovery & Menu | Partially implemented | `frontend/src/pages/DiscoveryPage.tsx` | Add a **Recommended for You** strip (Feature A) showing concise reason badges, plus loading/error feedback when API fails. |
| Genie Chat & Streaming | Fully implemented and verified | `frontend/src/pages/GenieChatPage.tsx`, `ToolTracePanel.tsx` | Progressive SSE text deltas, expandable tool traces, safety block badges, inline previews, usual-order quick action. |
| Live Cart, Confirm, Track, History | Partially implemented | `CartPanel.tsx`, `ConfirmationPage.tsx`, `OrderTrackingPage.tsx`, `OrderHistoryPage.tsx` | Add `last_updated` timestamp & SSE connection status in `OrderTrackingPage.tsx`; add error state display in `OrderHistoryPage.tsx`. |

---

## 9. Summary Counts

| Classification | Count |
| --- | --- |
| Fully implemented and verified | 26 |
| Partially implemented | 5 |
| Requires improvement | 5 |
| Implemented but not tested | 1 (`thoughtSignature` round-trip in `llm_provider.py`) |
| Missing | 5 (M6 `multiturn`/`safety`/`e2e` modes, Feature A, Feature C, Feature E documented as optional) |
