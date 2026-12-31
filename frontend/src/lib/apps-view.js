// Visualização da tela Apps e do Início [C22]: Átrio (ícones grandes),
// cards [C3], lista ou compacto denso; tamanho pequeno/médio/grande;
// mostrar ou ocultar domínio, estado e descrição; agrupado ou tudo junto.
// A escolha fica nas preferências deste aparelho. Sem escolha, o padrão
// atual continua: cards médios, domínio e estado visíveis, agrupado.
// A preferência antiga (appsView/compactApps) é respeitada na migração.
export const APPS_VIEWS = ['cards', 'lista'];
export const APPS_LAYOUTS = ['atrio', 'cards', 'lista', 'compacto'];
export const APPS_SIZES = ['pequeno', 'medio', 'grande'];

export const DEFAULT_APPS_LAYOUT = {
  mode: 'cards',
  size: 'medio',
  showDomain: true,
  showState: true,
  showDescription: false,
  grouped: true,
};

export function resolveAppsView(prefs = {}) {
  if (APPS_VIEWS.includes(prefs.appsView)) return prefs.appsView;
  return prefs.compactApps ? 'lista' : 'cards';
}

export function withAppsView(prefs = {}, view) {
  return { ...prefs, appsView: APPS_VIEWS.includes(view) ? view : 'cards' };
}

const bool = (v, fallback) => (typeof v === 'boolean' ? v : fallback);

export function resolveAppsLayout(prefs = {}) {
  const saved = prefs.appsLayout && typeof prefs.appsLayout === 'object' ? prefs.appsLayout : {};
  const legacyMode = resolveAppsView(prefs);
  return {
    mode: APPS_LAYOUTS.includes(saved.mode) ? saved.mode : legacyMode,
    size: APPS_SIZES.includes(saved.size) ? saved.size : DEFAULT_APPS_LAYOUT.size,
    showDomain: bool(saved.showDomain, DEFAULT_APPS_LAYOUT.showDomain),
    showState: bool(saved.showState, DEFAULT_APPS_LAYOUT.showState),
    showDescription: bool(saved.showDescription, DEFAULT_APPS_LAYOUT.showDescription),
    grouped: bool(saved.grouped, DEFAULT_APPS_LAYOUT.grouped),
  };
}

// Grava o remendo validado e mantém appsView antigo em sincronia,
// para telas/versões que ainda leem só ele não voltarem atrás.
export function withAppsLayout(prefs = {}, patch = {}) {
  const next = resolveAppsLayout({ ...prefs, appsLayout: { ...resolveAppsLayout(prefs), ...patch } });
  return { ...prefs, appsLayout: next, appsView: next.mode === 'lista' ? 'lista' : 'cards' };
}

// Variante do AppCard para cada modo.
export function variantForMode(mode) {
  return { atrio: 'atrio', cards: 'tile', lista: 'list', compacto: 'compact' }[mode] ?? 'tile';
}

// Tudo junto: uma seção só, na ordem em que os apps aparecem agrupados
// (soltos primeiro, depois cada grupo). Não mexe nos grupos salvos.
export function flattenSections(sections = []) {
  const apps = sections.flatMap((s) => s.apps ?? []);
  const shown = sections.flatMap((s) => s.shown ?? s.apps ?? []);
  return [{ id: null, name: null, apps, shown }];
}
