// Regras da aba Diagnóstico. Os dados vêm de /api/apps/{nome}/diagnosis.
export const DIAGNOSIS_STATES = {
  ok: { label: 'Sem problemas', tone: 'green' },
  attention: { label: 'Aviso', tone: 'amber' },
  problem: { label: 'Não responde', tone: 'red' },
};

// Causas em ordem: a primeira é a mais provável. Causa só de aviso não entra na contagem de problemas.
export const problemCount = (diagnosis) => (diagnosis?.causes ?? []).filter((c) => c.level === 'problem').length;

export function diagnosisSummary(diagnosis) {
  if (!diagnosis) return '';
  if (diagnosis.state === 'ok') return 'Nada impede o app de responder.';
  const n = problemCount(diagnosis);
  if (n) return `${n} ${n === 1 ? 'causa provável' : 'causas prováveis'}. A primeira é a mais provável.`;
  return 'Sem problema, só um aviso.';
}
