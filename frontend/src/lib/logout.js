// Sair da conta: um caminho só para o menu da conta, o Ctrl+K e a sessão em
// Configurações. Encerra a sessão neste navegador e recarrega para o login.
export async function logout() {
  await fetch('/api/auth/logout', { method: 'POST', credentials: 'same-origin' });
  location.reload();
}
