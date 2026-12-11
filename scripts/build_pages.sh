#!/usr/bin/env bash
# Cloudflare build for the offline cloud preview: the full React portal on / and the engineering
# CAD portal on /engineering/. It is the Cloudflare Worker "hydrates" build command (`bash scripts/build_pages.sh`);
# wrangler.jsonc serves the output, frontend/dist. See docs/webapp_auth_and_deployment.md.
# No instrument backend is bundled: the portal shows offline in the cloud.
set -euo pipefail
cd "$(dirname "$0")/.."
npm --prefix frontend ci
VITE_MH100_STATIC_PREVIEW=true npm --prefix frontend run build
node scripts/build_full_webapp.mjs
