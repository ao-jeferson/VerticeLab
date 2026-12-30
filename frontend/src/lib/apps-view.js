// Visualização da tela Apps: cards estilo Átrio (ícone protagonista) ou lista.
// A escolha fica nas preferências do navegador; sem escolha, cards é o padrão
// (também no celular). A preferência antiga compactApps vira lista, para quem
// já tinha escolhido o modo denso não perder a escolha.
export const APPS_VIEWS = ['cards', 'lista'];

export function resolveAppsView(prefs = {}) {
  if (APPS_VIEWS.includes(prefs.appsView)) return prefs.appsView;
  return prefs.compactApps ? 'lista' : 'cards';
}

export function withAppsView(prefs = {}, view) {
  return { ...prefs, appsView: APPS_VIEWS.includes(view) ? view : 'cards' };
}
