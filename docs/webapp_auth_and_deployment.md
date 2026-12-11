# MH-100 local lab dashboard authentication

With the environment variable MH100_API_KEY set, the operator logs in through the dashboard. POST /api/auth/login accepts the shared access key in its JSON body and sets a 12-hour HMAC-signed HttpOnly, SameSite=Strict cookie. The Secure flag is set on HTTPS. REST, WebSocket and the video MJPEG feed authenticate with this cookie automatically; the raw key is never bundled in the frontend, persisted in browser storage or appended to the browser URL. Rotate MH100_API_KEY to invalidate prior signed sessions.

Existing header and query-based API-key compatibility remains for existing scripts, but query credentials risk log exposure and must be avoided. The demo's default without MH100_API_KEY is unauthenticated; keep it bound to localhost only.

This is LOCAL LAB monitoring, not an internet-facing authentication system. There is no reverse-proxy hardening, network-level rate limiting or independent security penetration test. Do not expose to a public network without institutionally reviewed infrastructure, TLS, proper CORS and network segmentation. The application remains MONITORING ONLY; it cannot operate hardware or replace safety controls.


**Login-shell regression (2026-11-18):** the original cookie-protected API middleware also blocked the '/' app shell and /assets, making it impossible to render the login form in a real browser. The middleware now allows non-/api HTTP paths (HTML, JS, CSS, favicon and SPA deep links) while enforcing the shared key or signed session on every /api/* route except login/status/logout. WebSocket authentication remains separate. This change is covered by a backend regression test and the Chromium end-to-end acceptance run. An unauthenticated visitor may load the UI bundle but must not read protected scientific data.

## Individual accounts and roles

By default (no `MH100_API_KEY`, no accounts) the app is open, as on a single isolated bench. With only `MH100_API_KEY` set it behaves as described above and the shared key has full access. **Once at least one account exists, people sign in with their own user name and password and roles apply:**

| Role | Can do |
|---|---|
| **Viewer** | Open runs and records, watch live monitoring, view charts and the timeline, download run packages and evidence. Cannot change anything. |
| **Operator** | Everything a Viewer can, plus create, start, pause, resume and finish runs, confirm steps, add notes, flags and chart notes, track a plan, and save the instrument source. |

- Create or change an account on the machine that holds the data directory: `python -m mh100_app.users add alice --role operator` (the password is prompted for, or read from `MH100_NEW_PASSWORD`; at least 10 characters). `list` and `disable <name>` are also available. Passwords are stored as salted scrypt hashes.
- The server enforces the role on every request that changes data, on the current and the legacy endpoints alike; a Viewer receives `403` with code `read_only_role` and nothing is saved. Calculator-style requests that store nothing (`/api/setup/inspect`, `/api/kinetics/*`) stay open to Viewers. The dashboard also disables the matching buttons.
- Roles and account status are read on every request, so changing a role or disabling a user takes effect at once, even for a signed-in browser. Disabling the last account does not switch access control off.
- With accounts present the **shared key becomes read-only** (it may read, never change), so every change is attributable to a person. Scripts that need to write must use a user account.
- The signed-in user is stored with each new run event (created, checklist, started, paused, resumed, finished, steps, notes), review note, review flag, chart note and plan-tracking change. The portal timeline, the notes list and the run package (`run/notes.json`, `run/plan_tracking.json`) show it. Older records have no user. Legacy experiment events and protocol-run notes are blocked for Viewers but do not store a user.
- Five failed sign-ins for a name within a minute are refused for the next minute.

## Cloudflare Pages deployment (offline cloud preview, from 2026-12-11)

The offline cloud preview (the full React portal on `/`, the engineering CAD portal on `/engineering/`) is
hosted on **Cloudflare Pages**, built by Cloudflare from this repository whenever `main` changes. It replaced
the Vercel deployment (`https://mh100-reactor-viewer.vercel.app/`), whose GitHub integration could not see
this private repo and whose token-based workflow never ran. The build runs on Cloudflare, not in GitHub
Actions, so it uses no Actions minutes.

What is deployed is static: no instrument backend and no control path. `functions/api/[[path]].js` and
`functions/ws/[[path]].js` answer every `/api/*` and `/ws/*` request with 404, so the portal shows its offline
preview, as before.

**One-time setup (repo owner, in the Cloudflare dashboard; it needs your Cloudflare and GitHub sign-in):**
1. Workers & Pages -> Create -> Pages -> Connect to Git. Authorise Cloudflare's GitHub app for this
   repository only, and pick it.
2. Build settings:
   - Production branch: `main`
   - Framework preset: None
   - Build command: `bash scripts/build_pages.sh`
   - Build output directory: `frontend/dist`
   - Root directory: (leave empty: the repository root, where `functions/` is)
3. Environment variables (Production and Preview):
   - `NODE_VERSION` = `22`
   - `SKIP_DEPENDENCY_INSTALL` = `1` (the build script installs the frontend itself; this stops the builder
     trying to install the Python project from `pyproject.toml`)
4. Save and deploy. The site is at `https://<project-name>.pages.dev/`.
5. **Access.** A Pages site is public by default. The Vercel deployment was signed-in only; to keep that,
   put the site behind Cloudflare Access (Zero Trust -> Access -> Applications -> Self-hosted, for
   `<project-name>.pages.dev`, with an allow policy for your team's emails). Pages' own setting
   (Settings -> General -> Access policy) covers preview deployments only, not the production URL.
6. Builds for branches other than `main` become preview deployments. To build `main` only: Settings ->
   Builds & deployments -> Preview deployments -> None.

Each deployment in the Pages dashboard is listed against its commit SHA, which answers "is the live site
current with `main`".

To check the build locally: `bash scripts/build_pages.sh`, then serve `frontend/dist`.
