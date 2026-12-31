// Portas em escuta identificadas (Configurações > Certificados e portas).
// O backend manda a evidência (container que publica, processo dono, endereço);
// aqui só se ordena, filtra e monta o texto. Sem evidência, "não identificado":
// o serviço conhecido pela porta é pista, nunca o dono.

export function sortPorts(items) {
  return [...(items ?? [])].sort((a, b) =>
    a.porta - b.porta
    || String(a.protocolo).localeCompare(String(b.protocolo))
    || String(a.endereco).localeCompare(String(b.endereco)));
}

export function filterPorts(items, query) {
  const q = String(query ?? '').trim().toLowerCase();
  if (!q) return sortPorts(items);
  return sortPorts(items).filter((p) => [
    p.porta, p.protocolo, p.endereco, p.container, p.processo,
    p.servico_conhecido, p.pid,
  ].some((v) => String(v ?? '').toLowerCase().includes(q)));
}

// Nome de exibição do dono: app instalado quando o container é de um app,
// senão o container, senão o processo. Vazio = sem evidência.
export function ownerName(item, appNameOf) {
  if (item?.container) return appNameOf?.(item.container) ?? item.container;
  return item?.processo ?? '';
}

export function exposureKey(item) {
  if (item?.exposicao === 'local') return 'certs.exposure.local';
  if (item?.exposicao === 'endereco') return 'certs.exposure.address';
  return 'certs.exposure.all';
}
