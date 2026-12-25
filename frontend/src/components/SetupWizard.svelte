<script>
  // Assistente de primeiro uso: uma etapa por vez. Cada etapa grava na API
  // (/api/auth/password e /api/setup/*). Ao concluir, o backend sobe Traefik,
  // Cloudflare, Komodo e Kopia com o domínio e o token salvos aqui.
  import { createEventDispatcher } from 'svelte';
  import { apiPost } from '../lib/api.js';

  export let user = null;
  export let status = { steps: {} };

  const dispatch = createEventDispatcher();
  const STEPS = ['Senha', 'Domínio', 'Repositório', 'Token', 'Concluir'];

  let step = user?.must_change_password ? 0 : 1;
  let current = '', next = '', confirm = '';
  let domain = '', tunnelToken = '';
  let repoUrl = '', branch = 'main', gitEmail = '';
  let token = '';
  let busy = false, err = '', info = '';

  function fail(e) { err = e.message || 'Algo deu errado. Tente de novo.'; }

  async function savePassword() {
    err = '';
    if (next !== confirm) { err = 'As senhas não conferem.'; return; }
    busy = true;
    try {
      await apiPost('/api/auth/password', { current, new: next });
      current = next = confirm = '';
      step = 1;
    } catch (e) { fail(e); }
    finally { busy = false; }
  }

  async function saveDomain() {
    err = '';
    const d = domain.trim().toLowerCase();
    if (!/^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$/.test(d)) { err = 'Informe um domínio válido, como cerbero.top.'; return; }
    busy = true;
    try {
      await apiPost('/api/setup/domain', { domain: d, cloudflare_tunnel_token: tunnelToken.trim() });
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

<section class="panel setup" style="max-width:560px;margin:6vh auto">
  <p class="muted">Primeiro uso · etapa {step + 1} de {STEPS.length}</p>
  <h1>{STEPS[step]}</h1>
  <ol class="steps" aria-label="Etapas do assistente">
    {#each STEPS as label, i}
      <li class:done={i < step} class:active={i === step}>{label}</li>
    {/each}
  </ol>

  {#if step === 0}
    <form on:submit|preventDefault={savePassword}>
      <p class="muted">{user?.must_change_password ? 'A senha inicial precisa ser trocada antes de continuar.' : 'Você pode trocar a senha agora ou pular.'}</p>
      <label>Senha atual <input class="search" type="password" bind:value={current} autocomplete="current-password" required/></label>
      <label>Nova senha <input class="search" type="password" bind:value={next} autocomplete="new-password" required/></label>
      <label>Confirmar nova senha <input class="search" type="password" bind:value={confirm} autocomplete="new-password" required/></label>
      {#if err}<p role="alert">{err}</p>{/if}
      <button class="btn" type="submit" disabled={busy}>Salvar senha</button>
      {#if !user?.must_change_password}<button class="btn secondary" type="button" on:click={() => step = 1}>Pular</button>{/if}
    </form>

  {:else if step === 1}
    <form on:submit|preventDefault={saveDomain}>
      <p class="muted">Domínio público do VerticeLab, como cerbero.top. Os serviços (painel, Komodo, Kopia) ficam em subdomínios dele.</p>
      <label>Domínio <input class="search" bind:value={domain} placeholder="cerbero.top" required/></label>
      <label>Token do túnel Cloudflare <input class="search" type="password" bind:value={tunnelToken} autocomplete="off" placeholder="opcional"/></label>
      <p class="muted">Sem o token do túnel, o acesso fica só na rede local. Ele é criado no painel Zero Trust da Cloudflare, em Networks → Tunnels.</p>
      {#if err}<p role="alert">{err}</p>{/if}
      <button class="btn" type="submit" disabled={busy}>Salvar domínio</button>
    </form>

  {:else if step === 2}
    <form on:submit|preventDefault={saveRepo}>
      <p class="muted">Repositório GitOps que guarda o estado dos apps. Use uma URL HTTPS.</p>
      <label>URL do repositório <input class="search" bind:value={repoUrl} placeholder="https://github.com/usuario/repo.git" required/></label>
      <label>Branch <input class="search" bind:value={branch}/></label>
      <label>E-mail para os commits <input class="search" type="email" bind:value={gitEmail} placeholder="opcional"/></label>
      {#if err}<p role="alert">{err}</p>{/if}
      <button class="btn" type="submit" disabled={busy}>Salvar repositório</button>
    </form>

  {:else if step === 3}
    <form on:submit|preventDefault={saveToken}>
      <p class="muted">O token (PAT) é a chave que deixa o VerticeLab ler e publicar no repositório. Fica guardado no banco e não é exibido de volta.</p>
      <ol class="muted">
        <li>No GitHub, abra Settings → Developer settings → Personal access tokens → Fine-grained tokens.</li>
        <li>Clique em Generate new token e escolha só o repositório GitOps.</li>
        <li>Em Repository permissions → Contents, marque Read and write.</li>
        <li>Gere o token e cole aqui. Ele começa com github_pat_.</li>
      </ol>
      <label>Token <input class="search" type="password" bind:value={token} autocomplete="off" placeholder="opcional agora"/></label>
      {#if status.steps?.github_token}<p class="muted">Já existe um token salvo. Deixe em branco para manter.</p>{/if}
      {#if err}<p role="alert">{err}</p>{/if}
      <button class="btn" type="submit" disabled={busy}>{token.trim() ? 'Salvar token' : 'Continuar sem token'}</button>
    </form>

  {:else}
    <p class="muted">Tudo pronto. Ao concluir, as dependências sobem com o domínio informado.</p>
    <ul>
      <li>Domínio: {domain.trim().toLowerCase() || (status.steps?.domain ? 'salvo' : 'não configurado')}</li>
      <li>Repositório: {repoUrl.trim() || 'salvo'} ({branch.trim() || 'main'})</li>
      <li>Token do GitHub: {status.steps?.github_token ? 'salvo' : 'não configurado'}</li>
    </ul>
    {#if info}<p class="muted" role="status">{info}</p>{/if}
    {#if err}<p role="alert">{err}</p>{/if}
    <button class="btn" on:click={finish} disabled={busy}>Concluir configuração</button>
  {/if}
</section>
