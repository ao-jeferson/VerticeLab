
export async function api(path) {
  const r = await fetch(path, { credentials: 'same-origin' });
  if (!r.ok) { const e = new Error(`${path}: HTTP ${r.status}`); e.status = r.status; throw e; }
  return r.json();
}
export async function apiPost(path, body, method = 'POST') {
  const r = await fetch(path, { method, credentials:'same-origin', headers:{'Content-Type':'application/json'}, body: JSON.stringify(body) });
  if (!r.ok) {
    // Quando a API explica o motivo (HTTPException com detail em texto), mostra a explicação em vez de só o status.
    let msg = `${path}: HTTP ${r.status}`;
    try { const j = await r.json(); if (typeof j.detail === 'string') msg = j.detail; } catch {}
    const e = new Error(msg); e.status = r.status; throw e;
  }
  return r.json();
}
