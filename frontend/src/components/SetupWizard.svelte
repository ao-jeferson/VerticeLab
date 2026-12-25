<script>
  // Assistente de primeiro uso: uma etapa por vez. Cada etapa grava na API
  // (/api/auth/password e /api/setup/*). Ao concluir, o backend sobe Traefik,
  // Cloudflare, Komodo e Kopia com o domínio e o token salvos aqui.
  import { createEventDispatcher } from 'svelte';
  import { apiPost } from '../lib/api.js';
  import { t } from '../lib/i18n.js';

  export let user = null;
  export let status = { steps: {} };

  const dispatch = createEventDispatcher();

  // Recomeçar: apaga o que foi preenchido e volta ao primeiro passo (usa o mesmo reset das Configurações).
  async function restart() {
    if (!confirm($t('wizard.restart.confirm'))) return;
    busy = true;
    try {
      await apiPost('/api/setup/reset', { confirm: 'RESETAR' });
      dispatch('reset');
    } catch (e) { fail(e); }
    finally { busy = false; }
  }
  const STEPS = ['Administrador', 'Domínio', 'Repositório', 'Token', 'Concluir'];

  let step = status?.needs_account ? 0 : 1;
  let adminUser = '', next = '', confirm = '';
  let domain = '', tunnelToken = '', exposure = 'tunnel', acmeEmail = '';
  let repoUrl = '', branch = 'main', gitEmail = '';
  let token = '';
  let busy = false, err = '', info = '';

  function fail(e) { err = e.message || 'Algo deu errado. Tente de novo.'; }

  async function saveAccount() {
    err = '';
    if (next !== confirm) { err = 'As senhas não conferem.'; return; }
    busy = true;
    try {
      // Cria o administrador e já abre a sessão: as próximas etapas usam o cookie.
      await apiPost('/api/setup/account', { username: adminUser.trim(), password: next });
      next = confirm = '';
      step = 1;
    } catch (e) { fail(e); }
    finally { busy = false; }
  }

  async function saveDomain() {
    err = '';
    const d = domain.trim().toLowerCase();
    if (!/^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$/.test(d)) { err = 'Informe um domínio válido, como exemplo.com.'; return; }
    busy = true;
    try {
      await apiPost('/api/setup/domain', { domain: d, exposure, cloudflare_tunnel_token: tunnelToken.trim(), acme_email: acmeEmail.trim() });
      tunnelToken = '';
      step = 2;
    } catch (e) { fail(e); }
    finally { busy = false; }
  }

  async function saveRepo() {
    err = '';
    const url = repoUrl.trim();
    if (!/^https:\/\/\S+$/.test(url)) { err = 'Informe a URL HTTPS do repositório, como https://github.com/usuario/repo.git.'; return; }
    busy = true;
    try {
      await apiPost('/api/setup/config', { repo_url: url, branch: branch.trim() || 'main', git_user_email: gitEmail.trim() });
      step = 3;
    } catch (e) { fail(e); }
    finally { busy = false; }
  }

  async function saveToken() {
    err = '';
    busy = true;
    try {
      // O token vai no mesmo endpoint; o repositório é reenviado porque a API exige a URL.
      await apiPost('/api/setup/config', {
        repo_url: repoUrl.trim(), branch: branch.trim() || 'main',
        git_user_email: gitEmail.trim(), github_token: token.trim(),
      });
      token = '';
      step = 4;
    } catch (e) { fail(e); }
    finally { busy = false; }
  }

  async function finish() {
    err = '';
    info = 'Subindo Traefik, Cloudflare, Komodo e Kopia. Isso pode levar alguns minutos.';
    busy = true;
    try {
      await apiPost('/api/setup/complete', {});
      info = '';
      dispatch('done');
    } catch (e) { info = ''; fail(e); }
    finally { busy = false; }
  }
</script>

<section class="wiz vl-glass">
  <header class="wiz-head">
    <div class="wiz-brand">
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <path d="M4 5L12 19L20 5H15.5L12 11.5L8.5 5H4Z" fill="var(--vl-accent)" />
      </svg>
      <span>VerticeLab</span>
    </div>
    <span class="wiz-counter">{step + 1} / {STEPS.length}</span>
  </header>
  <button class="wiz-restart" type="button" on:click={restart} disabled={busy}>{$t('wizard.restart')}</button>

  <h1 class="wiz-title">{STEPS[step]}</h1>
  <ol class="wiz-steps" aria-label="Etapas do assistente">
    {#each STEPS as label, i}
      <li class:done={i < step} class:active={i === step}>
        <span class="wiz-dot"></span>{label}
      </li>
    {/each}
  </ol>

  {#if step === 0}
    <form class="wiz-form" on:submit|preventDefault={saveAccount}>
      <p class="muted">Crie o administrador do painel. Esta conta entra no VerticeLab depois da configuração.</p>
      <label class="field">Usuário <input class="vl-input" bind:value={adminUser} autocomplete="username" required /></label>
      <label class="field">Senha <input class="vl-input" type="password" bind:value={next} autocomplete="new-password" required /></label>
      <label class="field">Confirmar senha <input class="vl-input" type="password" bind:value={confirm} autocomplete="new-password" required /></label>
      {#if err}<p class="wiz-error" role="alert">{err}</p>{/if}
      <button class="vl-btn vl-btn-primary vl-btn-lg wiz-submit" type="submit" disabled={busy}>Criar administrador</button>
    </form>

  {:else if step === 1}
    <form class="wiz-form" on:submit|preventDefault={saveDomain}>
      <p class="muted">Domínio público do VerticeLab, como exemplo.com. Os serviços (painel, Komodo, Kopia) ficam em subdomínios dele.</p>
      <label class="field">Domínio <input class="vl-input" bind:value={domain} placeholder="exemplo.com" required /></label>
      <fieldset class="exposure">
        <legend>Como o domínio chega até aqui</legend>
        <label class="radio"><input type="radio" bind:group={exposure} value="tunnel" /> Cloudflare Tunnel (sem abrir portas)</label>
        <label class="radio"><input type="radio" bind:group={exposure} value="direct" /> Acesso direto (portas 80 e 443 abertas, HTTPS automático)</label>
      </fieldset>
      {#if exposure === 'tunnel'}
        <label class="field">Token do túnel Cloudflare <input class="vl-input" type="password" bind:value={tunnelToken} autocomplete="off" placeholder="opcional" /></label>
        <p class="muted">Sem o token do túnel, o acesso fica só na rede local. Ele é criado no painel Zero Trust da Cloudflare, em Networks → Tunnels.</p>
      {:else}
        <label class="field">E-mail para o certificado <input class="vl-input" type="email" bind:value={acmeEmail} autocomplete="email" placeholder="opcional" /></label>
        <p class="muted">O DNS do domínio precisa apontar para este servidor, e as portas 80 e 443 do roteador precisam chegar aqui. Os certificados são emitidos pelo Let's Encrypt.</p>
      {/if}
      {#if err}<p class="wiz-error" role="alert">{err}</p>{/if}
      <button class="vl-btn vl-btn-primary vl-btn-lg wiz-submit" type="submit" disabled={busy}>Salvar domínio</button>
    </form>

  {:else if step === 2}
    <form class="wiz-form" on:submit|preventDefault={saveRepo}>
      <p class="muted">Repositório GitOps que guarda o estado dos apps. Use uma URL HTTPS.</p>
      <label class="field">URL do repositório <input class="vl-input" bind:value={repoUrl} placeholder="https://github.com/usuario/repo.git" required /></label>
      <label class="field">Branch <input class="vl-input" bind:value={branch} /></label>
      <label class="field">E-mail para os commits <input class="vl-input" type="email" bind:value={gitEmail} placeholder="opcional" /></label>
      {#if err}<p class="wiz-error" role="alert">{err}</p>{/if}
      <button class="vl-btn vl-btn-primary vl-btn-lg wiz-submit" type="submit" disabled={busy}>Salvar repositório</button>
    </form>

  {:else if step === 3}
    <form class="wiz-form" on:submit|preventDefault={saveToken}>
      <p class="muted">O token (PAT) é a chave que deixa o VerticeLab ler e publicar no repositório. Fica guardado no banco e não é exibido de volta.</p>
      <ol class="wiz-list muted">
        <li>No GitHub, abra Settings → Developer settings → Personal access tokens → Fine-grained tokens.</li>
        <li>Clique em Generate new token e escolha só o repositório GitOps.</li>
        <li>Em Repository permissions → Contents, marque Read and write.</li>
        <li>Gere o token e cole aqui. Ele começa com github_pat_.</li>
      </ol>
      <label class="field">Token <input class="vl-input" type="password" bind:value={token} autocomplete="off" placeholder="opcional agora" /></label>
      {#if status.steps?.github_token}<p class="muted">Já existe um token salvo. Deixe em branco para manter.</p>{/if}
      {#if err}<p class="wiz-error" role="alert">{err}</p>{/if}
      <button class="vl-btn vl-btn-primary vl-btn-lg wiz-submit" type="submit" disabled={busy}>{token.trim() ? 'Salvar token' : 'Continuar sem token'}</button>
    </form>

  {:else}
    <div class="wiz-form">
      <p class="muted">Tudo pronto. Ao concluir, as dependências sobem com o domínio informado.</p>
      <ul class="wiz-list">
        <li>Domínio: {domain.trim().toLowerCase() || (status.steps?.domain ? 'salvo' : 'não configurado')}</li>
        <li>Repositório: {repoUrl.trim() || 'salvo'} ({branch.trim() || 'main'})</li>
        <li>Token do GitHub: {status.steps?.github_token ? 'salvo' : 'não configurado'}</li>
      </ul>
      {#if info}<p class="muted" role="status">{info}</p>{/if}
      {#if err}<p class="wiz-error" role="alert">{err}</p>{/if}
      <button class="vl-btn vl-btn-primary vl-btn-lg wiz-submit" on:click={finish} disabled={busy}>Concluir configuração</button>
    </div>
  {/if}
</section>

<style>
  .exposure { border: 0; padding: 0; margin: 0; display: flex; flex-direction: column; gap: 8px; }
  .exposure legend { font-size: 12.5px; color: var(--vl-text-muted); margin-bottom: 4px; }
  .radio { display: flex; gap: 8px; align-items: center; font-size: 13.5px; }
  .wiz {
    width: min(560px, 92vw);
    margin: 8vh auto;
    padding: 28px;
    border-radius: var(--vl-radius-lg);
    color: var(--vl-text);
  }
  .wiz-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 18px;
  }
  .wiz-brand {
    display: flex;
    align-items: center;
    gap: 8px;
    font-weight: 700;
    letter-spacing: 0.02em;
  }
  .wiz-restart {
    background: none;
    border: 0;
    padding: 0;
    margin: -4px 0 12px;
    font-size: 12px;
    color: var(--vl-text-muted);
    text-decoration: underline;
    cursor: pointer;
    align-self: flex-start;
  }
  .wiz-counter {
    font-size: 12px;
    color: var(--vl-text-muted);
  }
  .wiz-title {
    margin: 0 0 14px;
    font-size: 22px;
    font-weight: 700;
  }
  .wiz-steps {
    list-style: none;
    padding: 0;
    margin: 0 0 22px;
    display: flex;
    flex-wrap: wrap;
    gap: 8px 14px;
    font-size: 12px;
    color: var(--vl-text-muted);
  }
  .wiz-steps li {
    display: flex;
    align-items: center;
    gap: 6px;
  }
  .wiz-dot {
    width: 8px;
    height: 8px;
    border-radius: 999px;
    border: 1px solid var(--vl-border-strong);
  }
  .wiz-steps li.done .wiz-dot {
    background: var(--vl-green);
    border-color: var(--vl-green);
  }
  .wiz-steps li.active {
    color: var(--vl-text);
    font-weight: 600;
  }
  .wiz-steps li.active .wiz-dot {
    background: var(--vl-accent);
    border-color: var(--vl-accent);
  }
  .wiz-form {
    display: flex;
    flex-direction: column;
    gap: 14px;
  }
  .field {
    display: flex;
    flex-direction: column;
    gap: 6px;
    font-size: 12.5px;
    color: var(--vl-text-muted);
  }
  .wiz-list {
    margin: 0;
    padding-left: 18px;
    display: flex;
    flex-direction: column;
    gap: 6px;
    font-size: 13px;
  }
  .wiz-error {
    margin: 0;
    color: var(--vl-red);
    font-size: 13px;
  }
  .wiz-submit {
    width: 100%;
    margin-top: 4px;
  }
  .muted {
    margin: 0;
    font-size: 13px;
    color: var(--vl-text-muted);
  }
</style>
