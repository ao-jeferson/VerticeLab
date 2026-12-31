// [C20] Itens do menu de três pontos de um container/app.
// Detalhes sempre; Ocultar/Mostrar só quando a tela sabe esconder (reaproveita [C16]).
export function containerMenuItems({ hidden = false, canToggleHidden = false } = {}) {
  const items = [{ id: 'details', labelKey: 'grid.detailsControls' }];
  if (canToggleHidden) {
    items.push({ id: 'toggle-hidden', labelKey: hidden ? 'grid.showContainer' : 'grid.hideContainer' });
  }
  return items;
}
