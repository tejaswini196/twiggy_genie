# Twiggy Genie — Implementation Plan (Checkpoint 2)

> Based on [REQUIREMENT_AUDIT.md](REQUIREMENT_AUDIT.md). Preserves existing architecture, dataset (`R001`–`R120`, `D0001`–`D3000`), and exact 8 MCP tool names. Deployment is excluded from this phase.

## 1. Checkpoint 3 — M1, M2, M3 & Feature C (Order Recovery)
- **Database & Models:**
  - `backend/app/models/preference.py`: Add `preferred_budget_min` (`Integer`, nullable) and `preferred_budget_max` (`Integer`, nullable).
  - `backend/app/models/cart.py`: Add `CartIdempotencyRecord` (`cart_id`, `idempotency_key`, `created_at`) with unique constraint to prevent duplicate cart quantity increments on retried `add_to_cart` calls.
  - `backend/alembic/versions/0003_budget_prefs_and_idempotency.py`: Migration for the two changes above.
- **Services & Schemas:**
  - `backend/app/services/preference_service.py`: Extend `PreferenceUpdateRequest`, `get_full_preferences`, and `upsert_preferences` with budget range fields and validation (`min <= max`).
  - `backend/app/schemas/cart.py` & `backend/app/services/cart_service.py`: Add optional `idempotency_key` to `AddCartItemRequest` and `add_item_to_cart`.
  - `backend/app/schemas/order.py` & `backend/app/services/order_service.py`: Expose `updated_at` in `OrderResponse` for Feature D real-time tracking.
  - `genie-agent/mcp_client.py`: Add bounded retry (up to 2 retries) for **read-only** MCP operations (`list_tools`, `search_restaurants`, `get_menu`, `view_cart`, `track_order`) only; never blindly retry mutating calls (`place_order`, `cancel_order`).
- **Tests:**
  - Add `test_agent_session_cross_user_isolation_and_expired_token` and `test_idempotent_add_to_cart` in `backend/tests/test_security_and_safety.py` / `test_commerce_api.py`.

## 2. Checkpoint 4 — M4 & M5 Hardening
- `genie-agent/safety.py`: Reject questions (`?`) and ambiguous confirmations (e.g., `"ok what is the ETA?"`, `"sure, wait"`) in `is_explicit_confirmation` and `is_explicit_high_value_confirmation`.
- `genie-agent/tests/test_genie_agent.py`: Add tests for `GeminiProvider` `thoughtSignature` round-trip, ambiguous/negative confirmations, and read-only MCP retry behavior.

## 3. Checkpoint 5 — M6 Multi-Mode Evaluation
- `evaluations/run_evals.py`: Add separate modes (`mcp`, `llm`, `multiturn`, `safety`, `e2e`) generating distinct reports under `evaluations/reports/<mode>_report.{json,md}` (and keeping `latest_report.*` for compatibility).
- Never fabricate results; report live LLM results only if actually executed.

## 4. Checkpoint 6 & 7 — Features A–E & Frontend Completion
- **Feature A (Recommendations):** New `backend/app/services/recommendation_service.py` + `GET /api/restaurants/recommendations` scoring safe dishes/restaurants by cuisine preference, budget, diet, spice preference, meal period, rating, availability, and prep time, with concise explanation strings.
- **Feature B (Preferences UI):** Update `frontend/src/pages/ProfilePage.tsx` with **Saved Food Preferences** CRUD (cuisines, spice level, budget min/max, favorite dishes, notes, save & delete).
- **Feature D (Real-Time Tracking UI):** Update `frontend/src/pages/OrderTrackingPage.tsx` to display `updated_at` ("Last updated") and live SSE connection indicator.
- **Discovery & History Polish:** Add **Recommended for You** strip & error handling in `frontend/src/pages/DiscoveryPage.tsx`, and error state handling in `frontend/src/pages/OrderHistoryPage.tsx`.
- **Feature E (Group Ordering):** Document as optional future architecture in `ARCHITECTURE.md` to avoid destabilizing single-user MCP contracts.

## 5. Checkpoint 8 — Docs & Final Report
- Update `README.md`, `ARCHITECTURE.md`, and generate `FINAL_IMPLEMENTATION_REPORT.md` with actual executed test counts and evaluation metrics.
