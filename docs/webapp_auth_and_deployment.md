# MH-100 local lab dashboard authentication

With the environment variable MH100_API_KEY set, the operator logs in through the dashboard. POST /api/auth/login accepts the shared access key in its JSON body and sets a 12-hour HMAC-signed HttpOnly, SameSite=Strict cookie. The Secure flag is set on HTTPS. REST, WebSocket and the video MJPEG feed authenticate with this cookie automatically; the raw key is never bundled in the frontend, persisted in browser storage or appended to the browser URL. Rotate MH100_API_KEY to invalidate prior signed sessions.

Existing header and query-based API-key compatibility remains for existing scripts, but query credentials risk log exposure and must be avoided. The demo's default without MH100_API_KEY is unauthenticated; keep it bound to localhost only.

This is SINGLE-OPERATOR LOCAL LAB monitoring, not an internet-facing or multiuser authentication system. There are no user roles, identity-linked research records, reverse-proxy hardening, rate limiting or independent security penetration tests. Do not expose to a public network without institutionally reviewed infrastructure, TLS, proper CORS and network segmentation. The application remains MONITORING ONLY; it cannot operate hardware or replace safety controls.


**Login-shell regression (2026-11-18):** the original cookie-protected API middleware also blocked the '/' app shell and /assets, making it impossible to render the login form in a real browser. The middleware now allows non-/api HTTP paths (HTML, JS, CSS, favicon and SPA deep links) while enforcing the shared key or signed session on every /api/* route except login/status/logout. WebSocket authentication remains separate. This change is covered by a backend regression test and the Chromium end-to-end acceptance run. An unauthenticated visitor may load the UI bundle but must not read protected scientific data.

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
