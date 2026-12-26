
// Quando a API explica o motivo (HTTPException com detail em texto), mostra a explicação em vez de só o status.
// code só existe nas rotas que o devolvem, para a tela reagir a uma causa.
async function failure(path, r) {
  const body = await r.json().catch(() => null);
  const e = new Error(typeof body?.detail === 'string' ? body.detail : `${path}: HTTP ${r.status}`);
  e.status = r.status;
  e.code = body?.code;
  return e;
}
export async function api(path) {
  const r = await fetch(path, { credentials: 'same-origin' });
  if (!r.ok) throw await failure(path, r);
  return r.json();
}
export async function apiPost(path, body, method = 'POST', options = {}) {
  const r = await fetch(path, { method, credentials:'same-origin', headers:{'Content-Type':'application/json'}, body: JSON.stringify(body), ...options });
  if (!r.ok) throw await failure(path, r);
  return r.json();
}
