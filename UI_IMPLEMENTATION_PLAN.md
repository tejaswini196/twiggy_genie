# Twiggy Genie — Frontend UI Implementation Plan

## 1. Current Frontend Architecture Summary
- **Framework & Styling:** React 18, TypeScript, Vite 6, Tailwind CSS (`brand-*` orange-and-white palette).
- **State Management:**
  - `AuthContext.tsx`: JWT persistence (`twiggy_token`), profile loading, `401` auto-logout, login/register/eval-token flows.
  - `CartContext.tsx`: Live cart state (`GET /api/cart`), CRUD operations, order preview (`OrderPreview`).
- **API & MCP Integration (`src/services/api.ts`):**
  - REST + SSE endpoints under `/api/*` proxied to FastAPI Commerce API (`8000`).
  - Genie AI chat streams via `POST /api/agent/chat` (`stream: true`), which orchestrates exclusively through the Twiggy MCP Server (`/mcp`, `8001`).
- **Navigation (`src/App.tsx`):**
  - Persistent `GenieChatPage` (kept mounted across tab switches with background activity dot) + `DiscoveryPage`, `ConfirmationPage`, `OrderTrackingPage`, `OrderHistoryPage`, `ProfilePage`, and desktop/mobile `CartPanel`.

---

## 2. Staged Implementation Plan

### Stage 1 — Genie AI Chat & Cart (Priority)
1. **Genie AI Chat (`src/pages/GenieChatPage.tsx`, new `src/components/GenieSearchResults.tsx`)**:
   - Handle `ev.type === 'tool_call'` in SSE stream to display live execution states:
     - `search_restaurants` → *"Searching Restaurants..."*
     - `get_menu` → *"Fetching Menu..."*
     - `add_to_cart` / `view_cart` → *"Updating Cart..."*
     - `preview_order` → *"Previewing Order..."*
     - `place_order` → *"Placing Order..."*
     - `track_order` / `cancel_order` → *"Checking Order..."*
   - Parse `toolCalls` (`search_restaurants`, `get_menu`) to render **structured restaurant & dish cards** inline in assistant messages:
     - Dish name, restaurant name, price (`₹`), rating (`★`), spice level (`0–5`), dietary category (`veg` / `jain` / `egg` / `nonveg`), and preparation time (`prep_minutes` / `eta_minutes`).
     - Functional **Add to Cart** button per dish wired to `CartContext.addItem()`, with single-restaurant conflict prompt if needed.
   - Preserve genuine SSE streaming, multi-turn conversation, voice input/reply, and MCP tool trace panel.
2. **Cart & Confirmation (`src/components/CartPanel.tsx`, `src/pages/ConfirmationPage.tsx`)**:
   - Add dish thumbnails (`getDishImage`) to each item in `CartPanel.tsx`.
   - Keep quantity `+/-`, remove item, restaurant cooking notes, backend subtotal/delivery/total, and **Preview Order**.
   - In `ConfirmationPage.tsx`, auto-refresh the `OrderPreview` whenever `cart.version` changes so stale previews are prevented, while preserving explicit confirmation and the separate second confirmation for orders above `₹2,000`.

### Stage 2 — Discover, Order Tracking, Order History, Profile & Preferences
3. **Discover (`src/pages/DiscoveryPage.tsx`)**:
   - Add **Dietary** filter (`All`, `Veg`, `Jain`, `Eggetarian`) and **Spice Level** filter (`Any Spice`, `Mild (0–1)`, `Medium (2–3)`, `Spicy (4–5)`) wired directly to `GET /api/restaurants` (`diet`, `min_spice`, `max_spice`).
4. **Order Tracking (`src/pages/OrderTrackingPage.tsx`, `src/components/LiveDeliveryMap.tsx`)**:
   - Verify real order status timeline (`Placed → Accepted → Preparing → Out for Delivery → Delivered`), order ID, ETA, last-updated time, live Leaflet map, and 30 km local zone guard.
5. **Order History (`src/pages/OrderHistoryPage.tsx`)**:
   - Add **Reorder** button (adds all items from a past order to cart via backend API, handling replace-cart cleanly) and **Cancel Order** button when `order.can_cancel` is true.
6. **Profile & Preferences (`src/pages/ProfilePage.tsx`)**:
   - Add **Favorite Dishes** tag/input controls alongside saved cuisines, spice level, min/max budget, and diet, keeping allergies strictly separated.

### Stage 3 — Integration & Testing
- Run TypeScript type-checking (`tsc -b`) and production build (`vite build`).
- Run backend, MCP, and Genie agent pytest suites (`52+` tests).
- Add and run frontend unit/integration tests for core UI logic and components.
