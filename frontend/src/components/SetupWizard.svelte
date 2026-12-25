<script>
  // Assistente de primeiro uso: uma etapa por vez. Cada etapa grava na API
  // (/api/auth/password e /api/setup/*). Não pede o que o compose já definiu.
  import { createEventDispatcher } from 'svelte';
  import { apiPost } from '../lib/api.js';

  export let user = null;
  export let status = { steps: {} };

  const dispatch = createEventDispatcher();
  const STEPS = ['Senha', 'Repositório', 'Token', 'Concluir'];

  let step = user?.must_change_password ? 0 : 1;
  let current = '', next = '', confirm = '';
  let repoUrl = '', branch = 'main', gitEmail = '';
  let token = '';
  let busy = false, err = '';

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

  async function saveRepo() {
    err = '';
    const url = repoUrl.trim();
    if (!/^https:\/\/\S+$/.test(url)) { err = 'Informe a URL HTTPS do repositório, como https://github.com/usuario/repo.git.'; return; }
    busy = true;
    try {
      await apiPost('/api/setup/config', { repo_url: url, branch: branch.trim() || 'main', git_user_email: gitEmail.trim() });
      step = 2;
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
      step = 3;
    } catch (e) { fail(e); }
    finally { busy = false; }
  }

  async function finish() {
    err = '';
    busy = true;
    try {
      await apiPost('/api/setup/complete', {});
      dispatch('done');
    } catch (e) { fail(e); }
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
    <form on:submit|preventDefault={saveRepo}>
      <p class="muted">Repositório GitOps que guarda o estado dos apps. Use uma URL HTTPS.</p>
      <label>URL do repositório <input class="search" bind:value={repoUrl} placeholder="https://github.com/usuario/repo.git" required/></label>
      <label>Branch <input class="search" bind:value={branch}/></label>
      <label>E-mail para os commits <input class="search" type="email" bind:value={gitEmail} placeholder="opcional"/></label>
      {#if err}<p role="alert">{err}</p>{/if}
      <button class="btn" type="submit" disabled={busy}>Salvar repositório</button>
    </form>

  {:else if step === 2}
    <form on:submit|preventDefault={saveToken}>
      <p class="muted">Token do GitHub com acesso ao repositório: leitura para ver o drift e escrita para publicar. Fica guardado no banco, não é exibido de volta.</p>
      <label>Token <input class="search" type="password" bind:value={token} autocomplete="off" placeholder="opcional agora"/></label>
      {#if status.steps?.github_token}<p class="muted">Já existe um token salvo. Deixe em branco para manter.</p>{/if}
      {#if err}<p role="alert">{err}</p>{/if}
      <button class="btn" type="submit" disabled={busy}>{token.trim() ? 'Salvar token' : 'Continuar sem token'}</button>
    </form>

  {:else}
    <p class="muted">Tudo pronto. Depois de concluir, o reset da configuração ainda não tem tela; ele existe na API (/api/setup/reset).</p>
    <ul>
      <li>Repositório: {repoUrl.trim()} ({branch.trim() || 'main'})</li>
      <li>Token do GitHub: {status.steps?.github_token ? 'salvo' : 'não configurado'}</li>
    </ul>
    {#if err}<p role="alert">{err}</p>{/if}
    <button class="btn" on:click={finish} disabled={busy}>Concluir configuração</button>
  {/if}
</section>
