// O VerticeLab é formado por vários containers do mesmo projeto do Compose. Na tela, é uma stack só.
export const PLATFORM_PROJECT = 'verticelab';

export function splitPlatform(containers) {
  const parts = containers.filter((c) => c.project === PLATFORM_PROJECT);
  const others = containers.filter((c) => c.project !== PLATFORM_PROJECT);
  if (!parts.length) return { stack: null, others };
  const running = parts.filter((c) => c.status === 'running').length;
  return { stack: { key: `p:${PLATFORM_PROJECT}`, name: 'VerticeLab', containers: parts, running, ok: running === parts.length }, others };
}

// Opções de Apps & GitOps: os apps e, no fim, o VerticeLab como um item só. Abre no primeiro app.
export function appChoices(apps) {
  const { stack, others } = splitPlatform(apps);
  return { others, platform: !!stack, first: others[0]?.name ?? (stack ? PLATFORM_PROJECT : null) };
}

export function countStacks(containers) {
  const { stack, others } = splitPlatform(containers);
  return others.length + (stack ? 1 : 0);
}
