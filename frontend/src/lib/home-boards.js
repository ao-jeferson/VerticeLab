// Home v4: quadros estilo Homarr. Casa/Mídia/Monitoramento/Jogos por padrão;
// item sem quadro salvo cai no primeiro quadro.
export const DEFAULT_BOARDS = [
  { id: 'casa', name: 'Casa', nameKey: 'hm.board.casa' }, { id: 'midia', name: 'Mídia', nameKey: 'hm.board.midia' },
  { id: 'monitoramento', name: 'Monitoramento', nameKey: 'hm.board.monitoramento' }, { id: 'jogos', name: 'Jogos', nameKey: 'hm.board.jogos' },
];
export function normalizeBoards(raw) {
  if (!Array.isArray(raw) || !raw.length) return [...DEFAULT_BOARDS];
  const seen = new Set(); const out = [];
  for (const b of raw.slice(0, 12)) {
    const id = String(b?.id ?? ''); const name = String(b?.name ?? '').trim().slice(0, 40);
    if (!/^[a-z0-9]{4,32}$/.test(id) || seen.has(id) || !name) continue;
    seen.add(id); out.push({ id, name });
  }
  return out.length ? out : [...DEFAULT_BOARDS];
}
export const activeBoardOf = (home) => {
  const boards = normalizeBoards(home?.boards);
  return boards.some((b) => b.id === home?.activeBoard) ? home.activeBoard : boards[0].id;
};
// [tipo, nome (ou chave hm.* quando traduzível), chave do login, chave do uso]
export const INTEGRATIONS = [
  ['jellyfin', 'Jellyfin', 'hm.integ.jellyfin.login', 'hm.integ.jellyfin.use'],
  ['sonarr', 'Sonarr', 'hm.integ.sonarr.login', 'hm.integ.sonarr.use'],
  ['radarr', 'Radarr', 'hm.integ.radarr.login', 'hm.integ.radarr.use'],
  ['qbittorrent', 'qBittorrent', 'hm.integ.qbittorrent.login', 'hm.integ.qbittorrent.use'],
  ['home-assistant', 'Home Assistant', 'hm.integ.home-assistant.login', 'hm.integ.home-assistant.use'],
  ['pihole', 'Pi-hole / AdGuard', 'hm.integ.pihole.login', 'hm.integ.pihole.use'],
  ['uptime-kuma', 'Uptime Kuma', 'hm.integ.uptime-kuma.login', 'hm.integ.uptime-kuma.use'],
  ['immich', 'Immich', 'hm.integ.immich.login', 'hm.integ.immich.use'],
  ['calendar-rss', 'hm.integ.calendarName', 'hm.integ.calendar-rss.login', 'hm.integ.calendar-rss.use'],
];
export function suggestIntegration(app) {
  const hay = `${app?.id ?? ''} ${app?.name ?? ''} ${app?.icon ?? ''}`.toLowerCase();
  return INTEGRATIONS.find(([kind]) => hay.includes(kind.replace('-assistant', '')) || hay.includes(kind))?.[0] ?? null;
}
export function parseParams(text) {
  const out = {};
  for (const line of String(text ?? '').split('\n')) {
    const i = line.indexOf('='); if (i < 1) continue;
    out[line.slice(0, i).trim()] = line.slice(i + 1).trim();
  }
  return out;
}
export const formatParams = (params = {}) => Object.entries(params).map(([k, v]) => `${k}=${v}`).join('\n');
