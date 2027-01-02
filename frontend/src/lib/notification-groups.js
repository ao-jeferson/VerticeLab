// Grupo, detalhe e atalho das notificações [C2]: funções puras, sem store, para testar direto.
const AUTH_ACTIONS = ['autenticação', 'auth', 'usuários'];

// Assunto repetido vira um grupo só: "auth: login de jef (10.200.1.4)" ×5, com
// primeira e última ocorrência. IP e número solto não separam grupo; usuário e
// app, sim — login falhado de outra pessoa é outro assunto.
export function notificationSubject(n) {
  const text = (n.text || '').toLowerCase()
    .replace(/(\d{1,3}\.){3}\d{1,3}/g, '#ip')
    .replace(/\d+(?:[.,]\d+)?/g, '#')
    .replace(/\s+/g, ' ').trim();
  return `${n.type || 'info'}:${n.app || ''}:${text}`;
}

export function groupNotifications(items) {
  const groups = new Map();
  for (const n of items || []) {
    const subject = notificationSubject(n);
    const g = groups.get(subject);
    if (!g) {
      groups.set(subject, { ...n, subject, items: [n], count: 1, first: n.time || '', latest: n.time || '' });
    } else {
      g.items.push(n);
      g.count += 1;
      if ((n.time || '') > g.latest) { g.latest = n.time; g.text = n.text; g.detail = n.detail ?? g.detail; }
      if ((n.time || '') < g.first) g.first = n.time;
    }
  }
  for (const g of groups.values()) g.items.sort((a, b) => (b.time || '').localeCompare(a.time || ''));
  return [...groups.values()].sort((a, b) => (b.latest || '').localeCompare(a.latest || ''));
}

// Origem legível do detalhe: app, usuário e IP quando o texto os traz.
export function notificationOrigin(n) {
  const text = `${n.action || ''} ${n.detail || n.text || ''}`;
  const ip = text.match(/(\d{1,3}\.){3}\d{1,3}/)?.[0] || '';
  const user = text.match(/login (?:falhou para|de) '?([\w.@-]+)'?/i)?.[1]
    || text.match(/parado por ([\w.@-]+)/i)?.[1] || '';
  const app = n.app
    || (['app', 'publicar'].includes((n.action || '').toLowerCase()) ? (n.detail || '').match(/^([\w-]+)/)?.[1] : '')
    || (n.text || '').match(/^(?:app|publicar):\s*([\w-]+)/i)?.[1]
    || (n.text || '').match(/^([\w-]+):\s*(?:parado|reiniciando|com falha)/i)?.[1] || '';
  return { app, user, ip };
}

// Atalho para onde resolver: navegação, nunca ação destrutiva disfarçada.
// Devolve { label, route?, section?, app?, tab? } ou null quando não há destino certo.
export function notificationTarget(n) {
  const { app } = notificationOrigin(n);
  const action = (n.action || '').toLowerCase();
  if (n.kind === 'backup' || action === 'backup') return { labelKey: 'notif.targetBackup', route: 'configuracoes', section: 'backup' };
  if (n.kind === 'disk' || n.kind === 'smart') return { labelKey: 'notif.targetStorage', route: 'operacao', host: 'storage' };
  if (n.kind === 'temp' || n.kind === 'memory') return { labelKey: 'notif.targetSensors', route: 'operacao', host: 'sensors' };
  if (action === 'publicar' || /gitops|komodo/.test((n.detail || '').toLowerCase())) {
    return { labelKey: 'notif.targetGitops', route: 'gitops', app };
  }
  if (n.type === 'auth' || AUTH_ACTIONS.includes(action)) {
    return { labelKey: 'notif.targetUsers', route: 'configuracoes', section: 'usuarios' };
  }
  if (app) return { labelKey: 'notif.targetAppLog', labelName: app, app, tab: 'logs' };
  if (n.level === 'alerta') return { labelKey: 'notif.targetOps', route: 'operacao' };
  return null;
}
