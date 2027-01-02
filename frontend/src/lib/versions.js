// Regras da tela de versões de um app. O histórico vem de /api/apps/{name}/versions,
// da versão mais nova para a mais antiga.
import { currentLocale, DEFAULT_LOCALE, DICT } from './i18n.js';
const pt = (key) => DICT[currentLocale()]?.[key] ?? DICT[DEFAULT_LOCALE][key] ?? key;

// Versões vizinhas da atual: destino de "Voltar" (mais antiga) e de "Avançar" (mais nova).
export function neighbors({ versions, can_back, can_forward }) {
  const pos = versions.findIndex((v) => v.current || v.pinned);
  return {
    back: can_back ? versions[pos + 1] ?? null : null,
    forward: can_forward ? versions[pos - 1] ?? null : null,
  };
}

// "committed": a versão foi para o Git, mas o Komodo não confirmou o deploy.
export function resultTone(result) {
  return result.status === 'committed' ? 'warn' : 'ok';
}

// Linhas de um diff do Git, sem os cabeçalhos do arquivo.
export function diffLines(diff) {
  const body = diff.search(/^@@ /m);
  if (body < 0) return [];
  return diff.slice(body).split('\n').filter((l) => !l.startsWith('\\')).map((l) => (
    l.startsWith('@@') ? { kind: 'gap', text: '⋯' }
      : { kind: { '+': 'add', '-': 'del' }[l[0]] ?? 'same', text: l }
  ));
}

export function historyError(e, tr = pt) {
  if (e.status === 404) return tr('av.versions.noHistory');
  if (e.status === 409) return tr('av.versions.repoNotSet');
  if (e.status === 502) return tr('av.versions.repoDownloadFail');
  return tr('av.versions.readFail').replace('{error}', e.message);
}

export function formatWhen(iso, timeZone, seconds = false, locale = currentLocale()) {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString(locale, { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit', ...(seconds && { second: '2-digit' }), timeZone });
}

// sha256:0123456789ab… : o bastante para comparar duas imagens a olho.
export function shortDigest(digest, tr = pt) {
  return digest ? `${digest.slice(0, 19)}…` : tr('av.versions.noDigest');
}
