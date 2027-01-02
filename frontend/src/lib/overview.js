// Regras da Visão Geral operacional. Só transforma dados reais das APIs;
// campo ausente continua ausente (null), nunca vira número de exemplo.

export const percentOf = (used, total) => (
  Number.isFinite(used) && Number.isFinite(total) && total > 0
    ? Math.max(0, Math.min(100, (100 * used) / total))
    : null
);

export const clampPercent = (value) => (
  Number.isFinite(value) ? Math.max(0, Math.min(100, value)) : null
);

// Pontos [instante, média, mínimo, pico] de /api/metrics viram uma linha SVG.
// Sem pelo menos dois pontos reais, não há linha para desenhar.
export function sparkline(points, width = 260, height = 54, max = null) {
  const values = (points ?? [])
    .map((p) => (Array.isArray(p) ? p[1] : p?.value))
    .filter(Number.isFinite);
  if (values.length < 2) return '';
  const top = Number.isFinite(max) && max > 0 ? max : Math.max(...values, 1);
  return values.map((value, i) => {
    const x = (i / (values.length - 1)) * width;
    const y = height - 3 - (Math.max(0, Math.min(top, value)) / top) * (height - 6);
    return `${i ? 'L' : 'M'}${x.toFixed(1)},${y.toFixed(1)}`;
  }).join(' ');
}

export function areaPath(points, width = 720, height = 190, max = null) {
  const line = sparkline(points, width, height, max);
  return line ? `${line} L${width},${height} L0,${height} Z` : '';
}

// /api/network guarda taxas instantâneas em bytes/s, já calculadas no servidor.
export function networkRates(samples) {
  return (samples ?? [])
    .filter((p) => Number.isFinite(p?.t) && Number.isFinite(p?.rx) && Number.isFinite(p?.tx))
    .map((p) => ({ t: p.t, rx: Math.max(0, p.rx), tx: Math.max(0, p.tx) }));
}

const DEPLOY_ACTIONS = new Set(['publicar', 'komodo']);
const DEPLOY_DETAIL = /aplicou a versão|reaplicado a partir do Git|enviado ao Git|Deploy de .* enviado/i;

// Implantações recentes: atividade real de publicação/deploy e commits do GitOps.
// Commit não prova sucesso do deploy, então ele sai como "Registrado", sem selo inventado.
export function deploymentItems(activity = [], history = [], limit = 4, labels = {}) {
  const fromActivity = (activity ?? [])
    .filter((a) => DEPLOY_ACTIONS.has((a.action || '').toLowerCase()) || DEPLOY_DETAIL.test(a.detail || ''))
    .map((a) => {
      const failed = /falh|erro|não|nao/i.test(a.detail || '');
      const name = (a.detail || '').split(/[: ]/)[0] || 'Deploy';
      return {
        id: `activity-${a.id}`,
        name,
        detail: a.detail || '',
        time: a.time || '',
        state: failed ? 'failed' : 'success',
        label: failed ? (labels.failed ?? 'Falhou') : (labels.success ?? 'Sucesso'),
      };
    });
  const seen = new Set(fromActivity.map((d) => `${d.name}:${d.time}`));
  const fromGit = (history ?? []).map((h) => ({
    id: `git-${h.hash}`,
    name: h.message || (labels.gitChange ?? 'Mudança no Git'),
    detail: h.hash ? `Commit ${h.hash}` : (labels.appsRepo ?? 'Repositório de apps'),
    time: h.date || '',
    state: 'recorded',
    label: labels.recorded ?? 'Registrado',
  })).filter((d) => !seen.has(`${d.name}:${d.time}`));
  return [...fromActivity, ...fromGit]
    .sort((a, b) => Date.parse(b.time || 0) - Date.parse(a.time || 0))
    .slice(0, limit);
}

// Próxima janela da agenda de backup. Sem app agendado, não há próximo backup.
export function nextBackupSlot(apps = [], settings = {}, now = new Date()) {
  const scheduled = (apps ?? []).filter((a) => ['daily', 'weekly'].includes(a.frequency));
  if (!scheduled.length || !Number.isFinite(settings.hour)) return null;
  const zone = settings.timezone || undefined;
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: zone, year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23', weekday: 'short',
  }).formatToParts(now);
  const get = (type) => parts.find((p) => p.type === type)?.value;
  const local = new Date(Date.UTC(
    Number(get('year')), Number(get('month')) - 1, Number(get('day')),
    Number(get('hour')), Number(get('minute')), Number(get('second')),
  ));
  const offset = local.getTime() - now.getTime();
  const candidates = [];
  for (const app of scheduled) {
    for (let add = 0; add < 8; add += 1) {
      const slotLocal = new Date(Date.UTC(
        Number(get('year')), Number(get('month')) - 1, Number(get('day')) + add, settings.hour, 0, 0,
      ));
      const weekday = slotLocal.getUTCDay();
      if (app.frequency === 'weekly' && weekday !== 0) continue;
      const slot = new Date(slotLocal.getTime() - offset);
      if (slot > now) { candidates.push(slot); break; }
    }
  }
  return candidates.sort((a, b) => a - b)[0] ?? null;
}

export function resolvedLastWeek(alertHistory = [], now = Date.now()) {
  const start = now - 7 * 24 * 60 * 60 * 1000;
  return (alertHistory ?? []).filter((a) => a.ended && Date.parse(a.ended) >= start).length;
}
