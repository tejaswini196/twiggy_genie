# Twiggy Genie — Requirement Improvement Report

## 1. Existing Implementation (Inspected)
1. **Genie AI Assistant (`frontend/src/pages/GenieChatPage.tsx`, `GenieSearchResults.tsx`, `ToolTracePanel.tsx`)**:
   - SSE streaming via `POST /api/agent/chat` (`genie-agent/agent.py` + `TwiggyMCPClient`), live tool execution badges, expandable MCP tool trace, structured MCP dish cards with Add to Cart, inline Order Preview, voice input & multi-language `preferred_language` propagation, and `speechSynthesis` voice matching.
2. **Discover Restaurants (`frontend/src/pages/DiscoveryPage.tsx`)**:
   - Restaurant search with city, cuisine, query, max price, min rating, dietary, spice-level, and open-only filters, debounced input, `Recommended for You` strip (`/api/restaurants/recommendations`), and menu modal with safety/allergen checks.
3. **Track Order (`frontend/src/pages/OrderTrackingPage.tsx`, `LiveDeliveryMap.tsx`)**:
   - Live SSE order updates (`GET /api/orders/{id}/stream`) with fallback polling, status timeline (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`), ETA countdown, `updated_at` timestamp, and Leaflet + OpenStreetMap map with 30 km local delivery zone guard.
4. **Order History (`frontend/src/pages/OrderHistoryPage.tsx`)**:
   - Order list with status badges, item summaries, cancel button (`can_cancel`), and reorder button.
5. **Profile & Preferences (`frontend/src/pages/ProfilePage.tsx`)**:
   - Profile editing (name, city, budget, delivery address + GPS capture, diet, allergens) and separate persistent `Saved Food Preferences` (`preferred_cuisines`, `preferred_spice_level`, `preferred_budget_min`, `preferred_budget_max`, `favorite_dishes`) stored via `/api/profile/preferences`.

---

## 2. Changes Made in This Pass
1. **Food Image & Dietary Accuracy (`frontend/src/utils/foodImages.ts`, `DiscoveryPage.tsx`, `GenieSearchResults.tsx`, `CartPanel.tsx`)**:
   - Split image pools into `VEG_SAFE_IMAGE_POOL` and `NONVEG_ONLY_IMAGES` (`Seafood`) so vegetarian/Jain/egg dishes (`veg_type !== 'nonveg'`) never receive seafood or meat images, even in fallback paths.
   - Added a neutral SVG data-URI placeholder (`NEUTRAL_FOOD_PLACEHOLDER`) when a matching image is unavailable.
   - Passed `veg_type` into `getDishImage(...)` and `getLocalFallbackImage(...)` across `DiscoveryPage`, `GenieSearchResults`, and `CartPanel`.
2. **Allergy & Dietary Safety (`frontend/src/pages/ConfirmationPage.tsx`)**:
   - Added per-item dietary category and allergen summary (`Allergens: ...`, `Allergens: None listed`, or `Allergens: Unknown`) directly on the `ConfirmationPage` order summary.
3. **Discover Sorting (`frontend/src/pages/DiscoveryPage.tsx`)**:
   - Added a `Sort` dropdown (`Recommended`, `Fastest Delivery`, `Highest Rated`, `Price: Low to High`) operating on backend-returned results.
4. **Genuine Tracking Without Fabricated Rider Locations (`frontend/src/components/LiveDeliveryMap.tsx`)**:
   - Removed the simulated `setInterval` moving rider coordinate interpolation from `LiveDeliveryMap.tsx` so the map never displays fabricated delivery-agent GPS coordinates.
   - Displays only the verified restaurant pin (`restaurantLat`, `restaurantLng`), verified delivery destination pin (`deliveryLat`, `deliveryLng`), route polyline, Haversine distance, and real backend order status.
5. **Order History Separation & Reorder Validation (`frontend/src/pages/OrderHistoryPage.tsx`)**:
   - Separated orders into **Active Orders** and **Past Orders** sections.
   - Updated `handleReorder` to validate restaurant open status (`api.getRestaurant`), item availability/safety (`api.getMenu`), and notify the user of any menu price changes before adding items to the cart.
6. **Profile Preference Validation (`frontend/src/pages/ProfilePage.tsx`)**:
   - Added validation for `preferred_spice_level` (`0–5`), non-negative `preferred_budget_min`, positive `preferred_budget_max`, and `min <= max` before submitting to `PUT /api/profile/preferences`.

---

## 3. Files Modified
- [foodImages.ts](file:///c:/Users/TEJASWINISUNKARABOIN/OneDrive/Desktop/twiggy-genie/frontend/src/utils/foodImages.ts)
- [GenieSearchResults.tsx](file:///c:/Users/TEJASWINISUNKARABOIN/OneDrive/Desktop/twiggy-genie/frontend/src/components/GenieSearchResults.tsx)
- [CartPanel.tsx](file:///c:/Users/TEJASWINISUNKARABOIN/OneDrive/Desktop/twiggy-genie/frontend/src/components/CartPanel.tsx)
- [ConfirmationPage.tsx](file:///c:/Users/TEJASWINISUNKARABOIN/OneDrive/Desktop/twiggy-genie/frontend/src/pages/ConfirmationPage.tsx)
- [DiscoveryPage.tsx](file:///c:/Users/TEJASWINISUNKARABOIN/OneDrive/Desktop/twiggy-genie/frontend/src/pages/DiscoveryPage.tsx)
- [LiveDeliveryMap.tsx](file:///c:/Users/TEJASWINISUNKARABOIN/OneDrive/Desktop/twiggy-genie/frontend/src/components/LiveDeliveryMap.tsx)
- [OrderHistoryPage.tsx](file:///c:/Users/TEJASWINISUNKARABOIN/OneDrive/Desktop/twiggy-genie/frontend/src/pages/OrderHistoryPage.tsx)
- [ProfilePage.tsx](file:///c:/Users/TEJASWINISUNKARABOIN/OneDrive/Desktop/twiggy-genie/frontend/src/pages/ProfilePage.tsx)

---

## 4. Tests Executed & Actual Results

### Frontend TypeScript & Production Build
- Command: `cd frontend; npx tsc --noEmit; npm run build`
- Result: **Passed** (`0` TypeScript errors; Vite production bundle built in `3.50s`).

### Backend, MCP, Safety, Confirmation, Tracking & Preference Suite
- Command: `.venv\Scripts\python.exe -m pytest backend\tests mcp-server\tests genie-agent\tests -v`
- Result: **52 passed, 0 failed in 33.26s**, covering:
  - Auth, profile & isolation (`backend/tests/test_auth_and_profile.py`: `9 passed`)
  - Commerce API, ETA, tracking lifecycle, recommendations, order confirmation & high-value gate (`backend/tests/test_commerce_api.py`: `10 passed`)
  - Delivery address validation (`backend/tests/test_delivery_address.py`: `5 passed`)
  - Preference persistence (`backend/tests/test_preferences.py`: `1 passed`)
  - Allergy, diet, prompt-injection, concurrency & security (`backend/tests/test_security_and_safety.py`: `11 passed`)
  - Conversation persistence & seed dataset (`test_conversation_persistence.py`: `4 passed`; `test_seed_dataset.py`: `1 passed`)
  - MCP server integration (`mcp-server/tests/test_mcp_server.py`: `2 passed`)
  - Genie AI agent (`genie-agent/tests/test_genie_agent.py`: `9 passed`)

---

## 5. Remaining Issues / Limitations
1. **Multiple Saved Delivery Addresses**: The backend `User` schema (`backend/app/models/user.py`) stores a single `delivery_address` (`delivery_lat`, `delivery_lng`) per user, so storing multiple persistent addresses is not supported without a new backend table/migration.
2. **Regional Voice Playback**: Browser `speechSynthesis` requires an OS/browser TTS voice pack for non-English languages (such as Telugu); when unavailable, the UI displays a fallback notice while keeping the text response in the selected language.
3. **Frontend DOM Test Runner**: `frontend/package.json` does not include Jest/Vitest/Playwright, so frontend verification is via `tsc --noEmit` + `vite build` alongside the 52 Python API/MCP/agent tests.
