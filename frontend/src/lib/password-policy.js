// Senha de usuário novo: mínimo de 12, com letra e número (re-auditoria
// v4.23, regra 3). Vale no front; o backend ainda aceita menos (Python 3,
// Rust 8) — a regra da tela é a mais forte das três.
export const NEW_USER_PASSWORD_MIN = 12;

export function newUserPasswordOk(password) {
  const value = String(password ?? '');
  return value.length >= NEW_USER_PASSWORD_MIN && /\p{L}/u.test(value) && /\d/.test(value);
}
