// Cloudflare Pages Function: the static cloud preview has no backend. Without this, Pages would answer
// /api/* with the portal's index.html (status 200); a plain 404 makes the portal show its offline preview
// on purpose, as it did on Vercel.
export function onRequest() {
  return new Response(JSON.stringify({ error: 'no backend in the static cloud preview' }), {
    status: 404,
    headers: { 'content-type': 'application/json', 'cache-control': 'no-store' },
  });
}
