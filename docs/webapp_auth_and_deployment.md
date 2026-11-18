# MH-100 local lab dashboard authentication

With the environment variable MH100_API_KEY set, the operator logs in through the dashboard. POST /api/auth/login accepts the shared access key in its JSON body and sets a 12-hour HMAC-signed HttpOnly, SameSite=Strict cookie. The Secure flag is set on HTTPS. REST, WebSocket and the video MJPEG feed authenticate with this cookie automatically; the raw key is never bundled in the frontend, persisted in browser storage or appended to the browser URL. Rotate MH100_API_KEY to invalidate prior signed sessions.

Existing header and query-based API-key compatibility remains for existing scripts, but query credentials risk log exposure and must be avoided. The demo's default without MH100_API_KEY is unauthenticated; keep it bound to localhost only.

This is SINGLE-OPERATOR LOCAL LAB monitoring, not an internet-facing or multiuser authentication system. There are no user roles, identity-linked research records, reverse-proxy hardening, rate limiting or independent security penetration tests. Do not expose to a public network without institutionally reviewed infrastructure, TLS, proper CORS and network segmentation. The application remains MONITORING ONLY; it cannot operate hardware or replace safety controls.


**Login-shell regression (2026-11-18):** the original cookie-protected API middleware also blocked the '/' app shell and /assets, making it impossible to render the login form in a real browser. The middleware now allows non-/api HTTP paths (HTML, JS, CSS, favicon and SPA deep links) while enforcing the shared key or signed session on every /api/* route except login/status/logout. WebSocket authentication remains separate. This change is covered by a backend regression test and the Chromium end-to-end acceptance run. An unauthenticated visitor may load the UI bundle but must not read protected scientific data.
