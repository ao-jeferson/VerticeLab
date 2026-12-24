
// Motor de temas encapsulados: manifesto + tokens validados.
// Nenhum JavaScript de tema é executado; só variáveis CSS da lista permitida.
export const ALLOWED_TOKENS = new Set([
  '--vl-bg','--vl-surface','--vl-surface-muted','--vl-border','--vl-text','--vl-text-muted',
  '--vl-accent','--vl-success','--vl-warning','--vl-danger','--vl-radius-card','--vl-radius-control',
  '--vl-panel-opacity','--vl-wallpaper-blur','--vl-wallpaper-overlay','--vl-font','--vl-space'
]);
const COLOR = /^#[0-9a-fA-F]{6}$/;
const LENGTH = /^\d+(\.\d+)?(px|rem)$/;
const NUMBER = /^0(\.\d+)?$|^1(\.0+)?$/;
const FONT = /^[A-Za-z0-9 ,\-'"]{1,80}$/;
export function validateTheme(m) {
  const errors = [];
  if (!m || typeof m !== 'object') return { ok:false, errors:['manifesto não é um objeto'] };
  for (const f of ['id','name','version','mode','tokens']) if (!m[f]) errors.push(`campo obrigatório ausente: ${f}`);
  if (m.id && !/^[a-z0-9][a-z0-9-]{1,60}$/.test(m.id)) errors.push('id inválido');
  if (m.mode && !['dark','light'].includes(m.mode)) errors.push('mode deve ser dark ou light');
  if (m.wallpaper && !/^(nenhum|[a-z0-9-]+\.(svg|webp|png|jpg))$/.test(m.wallpaper)) errors.push('wallpaper deve ser referência simples permitida');
  const tokens = m.tokens || {};
  for (const [k,v] of Object.entries(tokens)) {
    if (!ALLOWED_TOKENS.has(k)) { errors.push(`token não permitido: ${k}`); continue; }
    const s = String(v);
    if (/url\(|expression|javascript:|[;{}<>]/.test(s)) errors.push(`valor inseguro em ${k}`);
    else if (k.includes('radius') || k.includes('blur') || k === '--vl-space') { if (!LENGTH.test(s)) errors.push(`${k} deve ser comprimento px/rem`); }
    else if (k.includes('opacity') || k.includes('overlay')) { if (!NUMBER.test(s)) errors.push(`${k} deve ser número entre 0 e 1`); }
    else if (k === '--vl-font') { if (!FONT.test(s)) errors.push('fonte inválida'); }
    else if (!COLOR.test(s)) errors.push(`${k} deve ser cor #RRGGBB`);
  }
  return { ok: errors.length === 0, errors };
}
export function applyTheme(m, rootEl = document.documentElement) {
  const v = validateTheme(m);
  if (!v.ok) return v;
  rootEl.dataset.theme = m.mode;
  rootEl.dataset.themeId = m.id;
  for (const [k,val] of Object.entries(m.tokens)) rootEl.style.setProperty(k, String(val));
  return v;
}
