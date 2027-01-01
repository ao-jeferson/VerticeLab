// Hosts, licença por quantidade e agente Periphery: regras puras da tela.
// O servidor (Rust) é quem decide de verdade; aqui é só validação de
// formulário e leitura do veredito que ele devolve.

export function isTailnetAddress(raw) {
  const address = String(raw ?? '').trim().toLowerCase().replace(/\.$/, '');
  if (!address || address.length > 253) return false;
  const v4 = address.match(/^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$/);
  if (v4) {
    const parts = v4.slice(1).map(Number);
    return parts.every((n) => n >= 0 && n <= 255) && parts[0] === 100 && parts[1] >= 64 && parts[1] <= 127;
  }
  if (address.startsWith('fd7a:115c:a1e0:')) return /^[0-9a-f:]+$/.test(address);
  if (!address.endsWith('.ts.net')) return false;
  return address.split('.').every((label) =>
    label.length >= 1 && label.length <= 63
    && !label.startsWith('-') && !label.endsWith('-')
    && /^[a-z0-9-]+$/.test(label));
}

export function validHostName(raw) {
  const name = String(raw ?? '').trim();
  return name.length >= 1 && name.length <= 40
    && /^[A-Za-z0-9]/.test(name)
    && /^[A-Za-z0-9 _.-]+$/.test(name);
}

// Veredito da licença para a tela: quantos usados, qual o teto e se cabe outro.
export function licenseView(license) {
  const count = license?.host_count ?? 0;
  const limit = license?.effective_limit ?? null;
  return {
    count,
    limit,
    unlimited: limit == null,
    canAdd: license?.can_add ?? (limit == null || count < limit),
    overLimit: license?.over_limit ?? (limit != null && count > limit),
    plan: license?.plan ?? 'free',
  };
}

// Saúde do agente em chave de tradução; sem leitura é "unknown", nunca ok.
export function agentHealthKey(host) {
  const health = host?.agent?.health;
  if (health === 'ok') return 'hosts.agentOk';
  if (health === 'down') return 'hosts.agentDown';
  return 'hosts.agentUnknown';
}

export function agentUpdateAvailable(host) {
  return host?.agent?.update_available === true;
}
