// The offline cloud preview has no backend. /api/* and /ws/* reach this worker first (wrangler.jsonc) and get a
// plain 404, so the portal shows its offline preview on purpose instead of receiving index.html with status 200.
// Everything else is served from the static build.
export default {
  async fetch(request, env) {
    const { pathname } = new URL(request.url);
    if (pathname.startsWith('/api/') || pathname === '/api' || pathname.startsWith('/ws/') || pathname === '/ws') {
      return new Response(JSON.stringify({ error: 'no backend in the static cloud preview' }), {
        status: 404,
        headers: { 'content-type': 'application/json', 'cache-control': 'no-store' },
      });
    }
    return env.ASSETS.fetch(request);
  },
};
