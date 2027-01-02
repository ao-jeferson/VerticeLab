// Menu de contexto próprio do painel (botão direito): itens por contexto,
// sem cair no menu do sistema operacional. Lógica pura, testável.
export function contextMenuItems(ctx = {}) {
  const { kind = 'page', hasSelection = false, readOnly = false, canSearch = false, canSettings = false } = ctx;
  const item = (id, disabled = false, separatorBefore = false) => ({ id, labelKey: `context.${id}`, disabled, separatorBefore });
  if (kind === 'editable') {
    return [
      item('cut', !hasSelection || readOnly),
      item('copy', !hasSelection),
      item('paste', readOnly),
      item('selectAll', false, true),
    ];
  }
  if (kind === 'terminal') {
    return [item('copy', !hasSelection), item('paste')];
  }
  if (kind === 'link') {
    const items = [item('openLink'), item('openLinkTab'), item('copyLink')];
    if (hasSelection) items.push(item('copy', false, true));
    return items;
  }
  if (kind === 'image') {
    return [item('openImage'), item('copyImageAddress'), item('saveImage')];
  }
  if (kind === 'selection') {
    return [item('copy'), item('copyPageAddress', false, true)];
  }
  const items = [item('back'), item('forward'), item('reload'), item('copyPageAddress', false, true)];
  if (canSearch) items.push(item('search', false, true));
  if (canSettings) items.push(item('appearance'));
  return items;
}
