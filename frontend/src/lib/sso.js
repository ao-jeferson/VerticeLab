// Estado do login único (SSO) a partir do plano de /api/authelia/plan.
// Puro e testável: a tela só traduz o estado e mostra o próximo passo.
export function ssoState(plan) {
  if (!plan) return 'indisponivel';
  if (plan.status === 'sem_dominio' || !plan.domain) return 'sem_dominio';
  if (plan.sso_on && plan.authelia_on === true) return 'ligado';
  if (plan.authelia_on === true && (plan.users_ready || []).length > 0) return 'pronto';
  return 'desligado';
}

// Chave i18n do próximo passo, na ordem em que a pessoa precisa agir.
export function ssoNextStep(plan) {
  const state = ssoState(plan);
  if (state === 'sem_dominio') return 'sso.next.domain';
  if (state === 'ligado') return 'sso.next.protectApps';
  if (!(plan.users_ready || []).length) return 'sso.next.loginFirst';
  if (plan.authelia_on !== true) return 'sso.next.install';
  if (!plan.sso_on) return 'sso.next.enablePanel';
  return 'sso.next.protectApps';
}

export function canApply(plan) {
  return Boolean(plan && plan.status === 'plano' && plan.apply_enabled && (plan.users_ready || []).length > 0);
}
