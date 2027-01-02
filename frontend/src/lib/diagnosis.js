// Regras da aba Diagnóstico. Os dados vêm de /api/apps/{nome}/diagnosis.
export const DIAGNOSIS_STATES = {
  ok: { label: 'Sem problemas', labelKey: 'ap.diag.stateOk', tone: 'green' },
  attention: { label: 'Aviso', labelKey: 'ap.diag.stateAttention', tone: 'amber' },
  problem: { label: 'Não responde', labelKey: 'ap.diag.stateProblem', tone: 'red' },
};

// Causas em ordem: a primeira é a mais provável. Causa só de aviso não entra na contagem de problemas.
export const problemCount = (diagnosis) => (diagnosis?.causes ?? []).filter((c) => c.level === 'problem').length;

export function diagnosisSummary(diagnosis, tr) {
  if (!diagnosis) return '';
  if (diagnosis.state === 'ok') return tr ? tr('ap.diag.summaryOk') : 'Nada impede o app de responder.';
  const n = problemCount(diagnosis);
  if (n) return tr
    ? tr(n === 1 ? 'ap.diag.summaryOne' : 'ap.diag.summaryMany').replace('{count}', n)
    : `${n} ${n === 1 ? 'causa provável' : 'causas prováveis'}. A primeira é a mais provável.`;
  return tr ? tr('ap.diag.summaryWarning') : 'Sem problema, só um aviso.';
}

// Re-diagnóstico depois de uma ação: o achado sumiu, continua ou surgiram novos?
export function compareDiagnoses(before, after, causeId) {
  if (!before || !after) return null;
  const beforeIds = new Set((before.causes ?? []).map((c) => c.id));
  const afterIds = new Set((after.causes ?? []).map((c) => c.id));
  const fresh = [...afterIds].filter((id) => !beforeIds.has(id));
  if (fresh.length) return 'worse';
  if (causeId && beforeIds.has(causeId) && !afterIds.has(causeId)) return 'resolved';
  if (causeId && afterIds.has(causeId)) return 'still';
  return afterIds.size < beforeIds.size ? 'resolved' : 'still';
}

export function formatBytes(bytes) {
  if (bytes == null) return null;
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  let value = bytes, i = 0;
  while (value >= 1024 && i < units.length - 1) { value /= 1024; i += 1; }
  return `${value >= 100 ? Math.round(value) : value.toFixed(1)} ${units[i]}`;
}
