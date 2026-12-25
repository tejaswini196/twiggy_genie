# Twiggy Genie — UI & Requirement Gap Report

## 1. What Was Already Implemented
- **Order Confirmation Security (`backend/app/services/order_service.py`)**:
  - `preview_order`: generates CSPRNG `conf_` confirmation IDs (`secrets.token_urlsafe(24)`), validates `restaurant.is_open`, `check_dish_safety` for every cart item, non-empty `delivery_address`, computes SHA-256 `cart_hash` + `cart_version`, and sets `expires_at` (`confirmation_ttl_minutes`).
  - `place_order`: verifies confirmation existence (`400`), user ownership (`403 CONFIRMATION_USER_MISMATCH`), single-use (`409 CONFIRMATION_ALREADY_USED`), expiry (`400 CONFIRMATION_EXPIRED`), cart version & `cart_hash` match (`409 CART_MODIFIED`), restaurant open status (`409 RESTAURANT_CLOSED`), dish safety (`400`), high-value `> ₹2,000` secondary confirmation (`409 HIGH_VALUE_CONFIRMATION_REQUIRED`), and performs an atomic conditional `UPDATE ... WHERE used_at IS NULL` claim.
- **Allergy & Dietary Safety (`backend/app/services/safety_service.py`)**:
  - Fail-closed allergen checks (`allergens_known=False` or `allergens=None` are blocked); diet restrictions cannot be relaxed by query parameters.
- **Cart & Order Tracking (`backend/app/services/cart_service.py`, `frontend/src/pages/OrderTrackingPage.tsx`, `frontend/src/components/LiveDeliveryMap.tsx`)**:
  - Backend-computed subtotal, delivery fee, total, ETA, editable item notes (`PATCH /api/cart/items/{dish_id}`), and warnings.
  - Order Tracking displays real backend statuses (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` / `CANCELLED`), order ID, ETA, `updated_at` timestamp, SSE live stream + fallback polling, and interactive Leaflet map with 30 km local delivery zone guard.
- **Confirmation Page (`frontend/src/pages/ConfirmationPage.tsx`)**:
  - Displays restaurant, items, quantities, delivery address, subtotal, delivery fee, total, explicit confirmation button, separate `> ₹2,000` checkbox gate, and auto-refresh when cart items/notes change.

---

## 2. What Was Modified in This Pass
1. **Dish Recommendations & MCP Cards** (`frontend/src/components/GenieSearchResults.tsx`, `frontend/src/pages/DiscoveryPage.tsx`):
   - Added **allergen details** (`Allergens: ...`, `Allergens: None listed`, and explicit `Allergens: Unknown (cannot verify safety)`) on both MCP dish cards in Genie Chat and the `Recommended for You` strip in Discover.
   - Added **restaurant availability** (`Closed` badge) and disabled `Add to Cart` when a restaurant is closed or allergen information is unknown.
   - Added dietary label (`veg` / `jain` / `egg` / `nonveg`), spice level (`0–5`), and preparation time (`prep_minutes`) to recommendation cards in `DiscoveryPage.tsx`.
2. **Inline Order Preview in Genie Chat** (`frontend/src/pages/GenieChatPage.tsx`):
   - Added delivery address, subtotal, and delivery fee breakdown directly in the inline `Order Preview Ready` card.
3. **Cart Availability & Allergen Display** (`frontend/src/components/CartPanel.tsx`):
   - Added `Closed` restaurant badge, per-item allergen display, and disabled `Preview Order & Confirm` when `cart.restaurant.is_open` is `false`.

---

## 3. What Remains Incomplete
- **Frontend Automated Test Runner**: `frontend/package.json` does not currently include Jest, Vitest, or Playwright for automated browser/DOM unit tests. Frontend verification was performed via TypeScript strict checking (`tsc --noEmit`), Vite production bundling (`vite build`), and backend/MCP/agent integration tests.

---

## 4. Actual Test Results

### Frontend TypeScript & Production Build
- Command: `cd frontend; npx tsc --noEmit; npm run build`
- Result: **Passed** (`0` TypeScript errors; Vite built `dist/` cleanly in `6.34s`).

### Backend, Security & Genie Agent Validation Suite
- Command: `.venv\Scripts\python.exe -m pytest backend\tests\test_commerce_api.py backend\tests\test_security_and_safety.py genie-agent\tests\test_genie_agent.py -v`
- Result: **30 passed in 27.16s**, including:
  - **Cart modification after preview**: `test_cart_note_change_after_preview_invalidates_confirmation`, `test_order_confirmation_security_and_high_value_gate` — **PASSED**
  - **Unavailable / closed items**: `test_profile_change_or_restaurant_close_after_preview_blocks_order`, `test_cart_crud_and_safety_rejections` — **PASSED**
  - **Allergy restrictions (all 7 canonical allergens + unknown)**: `test_allergen_traps_peanut_dairy_shellfish_soy_egg_gluten_treenut` — **PASSED**
  - **Duplicate / concurrent confirmation**: `test_concurrent_order_placement_allows_exactly_one_order`, `test_order_confirmation_security_and_high_value_gate` — **PASSED**
  - **High-value (`> ₹2,000`) secondary confirmation**: `test_order_confirmation_security_and_high_value_gate`, `test_genie_enforces_double_confirmation_above_2000` — **PASSED**
