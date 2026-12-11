#!/usr/bin/env bash
# Cloudflare Pages build for the offline cloud preview: the full React portal on / and the engineering
# CAD portal on /engineering/. Set it as the Pages project's build command: `bash scripts/build_pages.sh`,
# with build output directory `frontend/dist`. See docs/webapp_auth_and_deployment.md.
# No instrument backend is bundled: the portal shows offline in the cloud.
set -euo pipefail
cd "$(dirname "$0")/.."
npm --prefix frontend ci
VITE_MH100_STATIC_PREVIEW=true npm --prefix frontend run build
node scripts/build_full_webapp.mjs
