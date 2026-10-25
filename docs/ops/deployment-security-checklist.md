# Deployment security checklist

> Decision HG-AUDIT-1025-13 (2026-10-25): the items in §1 are **hard preconditions** for any shared or remote deployment (another user, another machine, or a port reachable beyond localhost). A deployment that does not meet all of them stays local single-user.

## Current model (local single user only)

- `frontend/.env.local` `VITE_SIGFORGE_API_KEY` is compiled into the bundle by Vite; anyone who can load the UI can read the key.
- `api/auth.py`: `/api` GET routes are public by default; writes need the key; a fixed list of sensitive GETs (signed Binance account, decision pipeline, notifications, copilot, jobs, attribution) also needs it. `POST /api/binance/order` is always 403; real orders only go through `POST /trade` (Frozen Zone + HITL).
- The server is meant to listen on localhost.

## 1. Hard preconditions before a shared or remote deployment

1. **Session authentication replaces the bundled key**: per-user login, server-side sessions or short-lived tokens; no secret in the frontend bundle.
2. **Every `/api` GET is reviewed**: anything exposing account, positions, decisions, evidence or configuration requires an authenticated session; "public" is an explicit, listed choice.
3. **TLS** on every non-localhost listener; no plain HTTP.
4. **Secrets stay server-side**: `.env` and `core/secrets` providers are never reachable from a route or a bundled asset; rotate any key that was ever bundled.
5. **Order and approval paths unchanged**: `POST /api/binance/order` stays 403; `/trade` keeps D7 + C06–C08 + human approval; an AI agent never holds approval rights.
6. **Audit**: authentication events and every write are logged with the authenticated user.

## 2. Before each deployment

- [ ] §1 satisfied and recorded (who checked, when).
- [ ] `python -m sigforge.governance check` shows no FAIL; `security_boundary` PASS.
- [ ] Full test suite green.
- [ ] `frontend/dist` built without `VITE_SIGFORGE_API_KEY`.
