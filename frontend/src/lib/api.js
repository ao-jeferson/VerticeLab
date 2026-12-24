
export async function api(path) {
  const r = await fetch(path, { credentials: 'same-origin' });
  if (!r.ok) { const e = new Error(`${path}: HTTP ${r.status}`); e.status = r.status; throw e; }
  return r.json();
}
export async function apiPost(path, body) {
  const r = await fetch(path, { method:'POST', credentials:'same-origin', headers:{'Content-Type':'application/json'}, body: JSON.stringify(body) });
  if (!r.ok) { const e = new Error(`${path}: HTTP ${r.status}`); e.status = r.status; throw e; }
  return r.json();
}
