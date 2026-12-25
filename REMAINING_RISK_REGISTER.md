# Remaining Risk Register — Twiggy Genie

| ID | Risk / Gap | Classification | Current Behaviour & Impact | Mitigation / Next Step |
| --- | --- | --- | --- | --- |
| **R-01** | `evaluations/run_evals.py --mode llm` crashes with `AssertionError` in `conversation.py:179` | **Defect (Blocks M6 `--mode llm`)** | `_run_single_llm_intent()` instantiates `GenieAgent` with the default `.env` `ConversationStore` instead of `_LiveStack`'s in-memory `session_maker`. | Pass `conversation_store=ConversationStore(session_factory=stack.session_maker)` in `_run_single_llm_intent()`. |
| **R-02** | No browser automation (Playwright) test suite in `frontend/` | **Testing Gap** | Frontend is verified via `tsc --noEmit` + `vite build` and backend/MCP tests, not automated DOM clicks. | Install `@playwright/test` and add smoke tests for the 10 core user flows. |
| **R-03** | Stateless JWT has no server-side revocation list on logout | **Recommended Security Improvement** | `logout()` deletes `twiggy_token` from `localStorage`; a stolen token remains valid until `exp` (`1440` min). | Add a short-lived token TTL + refresh token or server-side `jti` blocklist for production. |
| **R-04** | Single `delivery_address` per `User` record | **Optional Enhancement** | `users` table stores one `delivery_address` (`delivery_lat`, `delivery_lng`), satisfying M1 & M5. | Add a `user_addresses` table + CRUD endpoints if multi-address management is desired later. |
| **R-05** | Regional TTS voices depend on OS/browser voice packs | **Environment Limitation** | Text replies use the selected language (`te-IN`, `hi-IN`, etc.), while `speechSynthesis` falls back with a warning if the OS lacks a matching voice pack. | Documented gracefully in `GenieChatPage.tsx`. |
