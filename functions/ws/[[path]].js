// Cloudflare Pages Function: no live telemetry socket in the static cloud preview (see functions/api).
export function onRequest() {
  return new Response('no backend in the static cloud preview', { status: 404, headers: { 'cache-control': 'no-store' } });
}
