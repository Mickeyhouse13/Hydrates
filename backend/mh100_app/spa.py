"""Same-origin React SPA fallback, without disguising missing assets/API paths as HTML."""
from pathlib import PurePosixPath
from starlette.exceptions import HTTPException
from starlette.staticfiles import StaticFiles

class SPAStaticFiles(StaticFiles):
    async def get_response(self, path, scope):
        try:
            return await super().get_response(path, scope)
        except HTTPException as exc:
            if exc.status_code != 404:
                raise
            # Only client-side React routes should fall back. Missing assets and API
            # endpoints must keep their 404s, never receive index.html.
            route = path.strip("/")
            if (route.startswith(("api/", "ws/", "docs/")) or
                    "." in PurePosixPath(route).name or route.startswith("_")):
                raise
            return await super().get_response("index.html", scope)
