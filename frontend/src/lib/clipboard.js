/** Copia um texto. Por HTTP no IP o navegador bloqueia navigator.clipboard, então há um plano B. */
export async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return copyFallback(text);
  }
}

/**
 * Copia um texto que ainda vai chegar (ex.: log buscado na API).
 * A escrita precisa nascer no clique: depois de um await o navegador
 * considera que o gesto acabou e bloqueia a cópia, principalmente no
 * celular. Com ClipboardItem a promessa entra na área de transferência
 * já no clique; sem ele, cai para o plano B ao resolver.
 */
export async function copyTextDeferred(textPromise) {
  try {
    if (typeof ClipboardItem !== 'undefined' && navigator.clipboard?.write) {
      const item = new ClipboardItem({
        'text/plain': textPromise.then((text) => new Blob([text], { type: 'text/plain' })),
      });
      await navigator.clipboard.write([item]);
      return true;
    }
  } catch {
    // Segue para o plano B com o texto resolvido.
  }
  return copyText(await textPromise);
}

function copyFallback(text) {
  const area = document.createElement('textarea');
  area.value = text;
  area.setAttribute('readonly', '');
  area.style.position = 'fixed';
  area.style.opacity = '0';
  document.body.append(area);
  area.focus();
  area.select();
  area.setSelectionRange(0, text.length);
  let ok = false;
  try { ok = document.execCommand('copy'); } catch { ok = false; }
  area.remove();
  return ok;
}
