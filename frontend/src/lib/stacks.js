// O VerticeLab é formado por vários containers do mesmo projeto do Compose. Na tela, é uma stack só.
export const PLATFORM_PROJECT = 'verticelab';

export function splitPlatform(containers) {
  const parts = containers.filter((c) => c.project === PLATFORM_PROJECT);
  const others = containers.filter((c) => c.project !== PLATFORM_PROJECT);
  if (!parts.length) return { stack: null, others };
  const running = parts.filter((c) => c.status === 'running').length;
  return { stack: { key: `p:${PLATFORM_PROJECT}`, name: 'VerticeLab', containers: parts, running, ok: running === parts.length }, others };
}
