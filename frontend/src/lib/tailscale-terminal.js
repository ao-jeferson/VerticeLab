// Regras puras da tela do terminal Tailscale. O servidor confere tudo de
// novo: aqui é só para a tela não oferecer o que será recusado.

export function validSshUser(user) {
  return /^[a-z_][a-z0-9_-]{0,31}$/.test(String(user ?? '').trim());
}

export function validSshPort(port) {
  const value = Number(port);
  return Number.isInteger(value) && value >= 1 && value <= 65535;
}

export function canOpenTerminal(host, key) {
  return Boolean(host?.online && host?.ssh_configured && key?.configured);
}

export function hostAddress(host) {
  return host?.addresses?.find((address) => !address.includes(':')) ?? host?.addresses?.[0] ?? '';
}

export function sortHosts(hosts) {
  return [...(hosts ?? [])].sort((a, b) =>
    Number(Boolean(b.online)) - Number(Boolean(a.online))
    || String(a.name ?? '').localeCompare(String(b.name ?? '')));
}
