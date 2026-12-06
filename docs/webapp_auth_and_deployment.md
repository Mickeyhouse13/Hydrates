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

## Vercel production deployment (reproducibility, 2026-11-19)

Every prior release of the offline cloud preview (alias `https://mh100-reactor-viewer.vercel.app/`,
Vercel project `prj_zdwE3rdkS3G8wiLVGvzoD19H4DDF`) was pushed **manually** from a developer's machine,
because Vercel's GitHub App integration returns `repo_not_found` against this private repo. That means
a push to `main` never implied the live site had actually updated, and there was no record of which
commit was live.

`/.github/workflows/vercel-deploy.yml` fixes this with a **token-based** deploy (the Vercel CLI
authenticated by an API token, not the git-app integration) that runs on every push to `main` and
deploys exactly what `vercel.json`'s `buildCommand` specifies -- the same build verified locally and in
`full-experimental-webapp.yml`. The job is skipped (not failed) until its secrets exist, so it is safe to
have merged before setup is complete.

**One-time setup (repo owner only -- do this outside of chat with Claude, since it needs your Vercel
account token):**
1. `npm install --global vercel` and `vercel login` on your own machine.
2. From the repo root, `vercel link` and choose the existing `mh100-reactor-viewer` project (do not
   create a new one). This writes `.vercel/project.json` locally (already gitignored).
3. Read `orgId` and `projectId` out of `.vercel/project.json`.
4. Create an access token at https://vercel.com/account/tokens.
5. Add three GitHub repo secrets -- via the GitHub web UI (Settings -> Secrets and variables -> Actions)
   or `gh secret set NAME --repo <owner>/<repo>` from your own terminal:
   - `VERCEL_TOKEN` (the token from step 4)
   - `VERCEL_ORG_ID` (`orgId` from step 3)
   - `VERCEL_PROJECT_ID` (`projectId` from step 3)

Once all three secrets exist, every push to `main` deploys automatically and the job summary records the
deployed URL against the commit SHA, so "is the live site current with `main`" becomes answerable from
the Actions history instead of asked and guessed at.
