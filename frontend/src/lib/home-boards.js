// Home v4: quadros estilo Homarr. Casa/Mídia/Monitoramento/Jogos por padrão;
// item sem quadro salvo cai no primeiro quadro.
export const DEFAULT_BOARDS = [
  { id: 'casa', name: 'Casa' }, { id: 'midia', name: 'Mídia' },
  { id: 'monitoramento', name: 'Monitoramento' }, { id: 'jogos', name: 'Jogos' },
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
export const INTEGRATIONS = [
  ['jellyfin', 'Jellyfin', 'URL + usuário/senha ou API key', 'sessões, continuar, novas mídias'],
  ['sonarr', 'Sonarr', 'URL + API key', 'fila, calendário, pedidos'],
  ['radarr', 'Radarr', 'URL + API key', 'fila, calendário, pedidos'],
  ['qbittorrent', 'qBittorrent', 'URL + usuário/senha', 'downloads, pausa/retoma'],
  ['home-assistant', 'Home Assistant', 'URL + token longo', 'entidades, cenas'],
  ['pihole', 'Pi-hole / AdGuard', 'URL + senha/token', 'bloqueios, ligar/desligar'],
  ['uptime-kuma', 'Uptime Kuma', 'URL + API key', 'monitores, incidentes'],
  ['immich', 'Immich', 'URL + API key', 'fotos novas, foto do dia'],
  ['calendar-rss', 'Calendário / RSS', 'iCal/CalDAV ou feed', 'hoje, lançamentos, notícias'],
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
