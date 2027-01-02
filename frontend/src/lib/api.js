
// Quando a API explica o motivo (HTTPException com detail em texto), mostra a explicação em vez de só o status.
// code só existe nas rotas que o devolvem, para a tela reagir a uma causa.
async function failure(path, r) {
  const body = await r.json().catch(() => null);
  const e = new Error(typeof body?.detail === 'string' ? body.detail : `${path}: HTTP ${r.status}`);
  e.status = r.status;
  e.code = body?.code;
  return e;
}
// timeoutMs/signal são opcionais: leitura longa (disco, limpeza) pode ser
// cancelada pela tela ou desistir sozinha, sem prender a navegação.
function withTimeout(options = {}) {
  const { timeoutMs, signal, ...rest } = options;
  if (!timeoutMs && !signal) return rest;
  const controller = new AbortController();
  const timer = timeoutMs ? setTimeout(() => controller.abort(new Error('timeout')), timeoutMs) : null;
  const onAbort = () => controller.abort(signal.reason);
  if (signal?.aborted) controller.abort(signal.reason);
  else signal?.addEventListener('abort', onAbort, { once: true });
  return {
    ...rest,
    signal: controller.signal,
    // Limpeza dos ouvintes quando a resposta chega (chamado em api/apiPost).
    done: () => { clearTimeout(timer); signal?.removeEventListener('abort', onAbort); },
  };
}

export async function api(path, options = {}) {
  const { done, ...fetchOptions } = withTimeout(options);
  try {
    const r = await fetch(path, { credentials: 'same-origin', ...fetchOptions });
    if (!r.ok) throw await failure(path, r);
    return r.json();
  } finally { done?.(); }
}
export async function apiPost(path, body, method = 'POST', options = {}) {
  const { done, ...fetchOptions } = withTimeout(options);
  try {
    const r = await fetch(path, { method, credentials:'same-origin', headers:{'Content-Type':'application/json'}, body: JSON.stringify(body), ...fetchOptions });
    if (!r.ok) throw await failure(path, r);
    return r.json();
  } finally { done?.(); }
}
