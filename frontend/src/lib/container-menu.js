// [C20][C21] Itens do menu de três pontos de um container/app.
// Com endereço: nova aba, painel/detalhes, copiar endereço e janela/pop-up.
// Sem endereço (ou parado, sem abrir): só painel/detalhes e copiar, se houver.
// Ocultar/Mostrar só quando a tela sabe esconder (reaproveita [C16]).
export function containerMenuItems({ hidden = false, canToggleHidden = false, canOpen = false, hasAddress = false, pinned = false, canPin = false } = {}) {
  const items = [];
  if (canOpen) items.push({ id: 'open-tab', labelKey: 'grid.openNewTab' });
  items.push({ id: 'details', labelKey: 'grid.openPanelDetails' });
  if (hasAddress) items.push({ id: 'copy-address', labelKey: 'grid.copyAddress' });
  if (canOpen) items.push({ id: 'open-window', labelKey: 'grid.openWindow' });
  if (canPin) items.push({ id: 'toggle-pin', labelKey: pinned ? 'grid.unpin' : 'grid.pin' });
  if (canToggleHidden) {
    items.push({ id: 'toggle-hidden', labelKey: hidden ? 'grid.showContainer' : 'grid.hideContainer' });
  }
  return items;
}
