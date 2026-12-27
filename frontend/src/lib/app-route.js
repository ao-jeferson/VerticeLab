// Endereço de um app no domínio: o que a tela pede antes de enviar. A regra final está em app/app_route.py.
const SUB_RE = /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/;
const RESERVED = ['vertice', 'komodo', 'kopia', 'traefik', 'authelia', 'www'];

// Mensagem para o campo, ou '' quando o nome serve.
export function subdomainProblem(text) {
  const name = (text || '').trim().toLowerCase();
  if (!SUB_RE.test(name)) return 'Use só letras, números e hífen, sem começar nem terminar com hífen.';
  if (RESERVED.includes(name)) return `${name} é nome da própria plataforma. Escolha outro.`;
  return '';
}

export const normalizeSubdomain = (text) => (text || '').trim().toLowerCase();
