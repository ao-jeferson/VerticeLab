<script>
  import RecoverView from './RecoverView.svelte';
  import BrandMark from '../../components/BrandMark.svelte';
  import { Lock, User, LogIn } from 'lucide-svelte';
  import { createEventDispatcher, onMount } from 'svelte';
  import { api, apiPost } from '../../lib/api.js';
  import VersionTag from '../../components/VersionTag.svelte';
  import Loading from '../../components/Loading.svelte';

  // Assistente começado e não concluído: o login serve para retomá-lo.
  export let resuming = false;

  const dispatch = createEventDispatcher();

  let username = '';
  let password = '';
  let remember = true;
  let recovering = false;
  let busy = false;
  let error = '';

  // Aberto pelo IP em um servidor com domínio: oferece o endereço HTTPS, se ele responder.
  let panelUrl = '';
  onMount(async () => {
    if (resuming || location.protocol === 'https:') return;
    const s = await api('/api/setup/public-address').catch(() => null);
    if (s?.open) panelUrl = s.url;
  });

  // Login real: POST /api/auth/login (cookie de sessão). Sem sessão, a API responde 401.
  async function handleLogin() {
    error = '';
    busy = true;
    try {
      await apiPost('/api/auth/login', { username: username.trim(), password });
      password = '';
      dispatch('login');
    } catch (e) {
      error = 'Usuário ou senha inválidos, ou muitas tentativas. Aguarde e tente de novo.';
    } finally {
      busy = false;
    }
  }
</script>

{#if recovering}
<div class="login-wrap">
  <div class="login-card vl-glass">
    <RecoverView onBack={() => (recovering = false)} />
  </div>
</div>
{:else}
<div class="login-wrap">
  <div class="login-card vl-glass">
    <div class="login-brand">
      <div class="brand-logo"><BrandMark size={26} /></div>
      <div>
        <h1>VerticeLab</h1>
        <p>Acesse o painel do seu homelab</p>
      </div>
    </div>

    {#if resuming}
      <div class="resume-note">
        <p>A configuração deste servidor começou e não foi concluída. Entre com o administrador já criado para continuar.</p>
        <details>
          <summary>Não tenho essa conta</summary>
          <p>Para recomeçar pela criação do administrador, rode no servidor e recarregue a página:</p>
          <code>docker exec verticelab-ui python -c "import auth; auth.reset_store()" && docker restart verticelab-ui</code>
        </details>
      </div>
    {/if}

    <form class="login-form" on:submit|preventDefault={handleLogin}>
      <label class="field">
        <span>Usuário</span>
        <div class="input-icon">
          <User size={16} />
          <input class="vl-input" type="text" bind:value={username} placeholder="admin" />
        </div>
      </label>

      <label class="field">
        <span>Senha</span>
        <div class="input-icon">
          <Lock size={16} />
          <input class="vl-input" type="password" bind:value={password} placeholder="••••••••" />
        </div>
      </label>

      <div class="login-opts">
        <label class="check-row">
          <input type="checkbox" bind:checked={remember} />
          <span>Manter conectado</span>
        </label>
        <button class="link-plain" type="button" on:click={() => (recovering = true)}>Esqueceu?</button>
      </div>


      {#if error}<p role="alert" class="login-error">{error}</p>{/if}

      <button type="submit" class="vl-btn vl-btn-primary vl-btn-lg full-btn" disabled={busy}>
        {#if busy}<Loading inline text="Entrando…" />{:else}<LogIn size={16} /> Entrar no painel{/if}
      </button>
    </form>
    {#if panelUrl}<p class="domain">Este painel também abre com HTTPS em <a href={panelUrl}>{panelUrl.replace('https://', '')}</a>.</p>{/if}
    <VersionTag />
  </div>
</div>
{/if}

<style>
  .link-plain { background: none; border: 0; padding: 0; font: inherit; color: var(--vl-accent-text); cursor: pointer; }
  .forgot-note { font-size: 12.5px; color: var(--vl-text-muted); margin: 8px 0 0; }
  .domain { margin: 0; font-size: 12.5px; text-align: center; color: var(--vl-text-muted); overflow-wrap: anywhere; }
  .domain a { color: var(--vl-accent-text); }
  .resume-note { font-size: 13px; color: var(--vl-text-muted); }
  .resume-note p { margin: 0 0 6px; }
  .resume-note summary { cursor: pointer; color: var(--vl-accent-text); }
  .resume-note code { display: block; margin-top: 6px; overflow-wrap: anywhere; color: var(--vl-text); }
  .login-wrap {
    min-height: calc(100vh - 96px);
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 16px;
  }

  .login-card {
    width: 100%;
    max-width: 400px;
    padding: 28px 24px;
    border-radius: var(--vl-radius-lg);
    display: flex;
    flex-direction: column;
    gap: 20px;
  }

  .login-brand {
    display: flex;
    align-items: center;
    gap: 12px;
  }

  .brand-logo {
    width: 44px;
    height: 44px;
    border-radius: 12px;
    background: var(--vl-accent);
    color: var(--vl-on-accent);
    display: flex;
    align-items: center;
    justify-content: center;
  }

  .login-brand h1 {
    margin: 0;
    font-size: 20px;
  }

  .login-brand p {
    margin: 2px 0 0;
    font-size: 12.5px;
    color: var(--vl-text-muted);
  }

  .login-form {
    display: flex;
    flex-direction: column;
    gap: 14px;
  }

  .field span {
    display: block;
    font-size: 12.5px;
    font-weight: 500;
    margin-bottom: 6px;
    color: var(--vl-text-muted);
  }

  .input-icon {
    position: relative;
    display: flex;
    align-items: center;
  }

  .input-icon :global(svg) {
    position: absolute;
    left: 12px;
    color: var(--vl-text-dim);
    pointer-events: none;
  }

  .input-icon input {
    padding-left: 36px;
  }

  .login-opts {
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-size: 12.5px;
  }

  .check-row {
    display: flex;
    align-items: center;
    gap: 6px;
    color: var(--vl-text-muted);
    cursor: pointer;
  }

  .login-opts a {
    color: var(--vl-accent-text);
    text-decoration: none;
  }

  .full-btn {
    width: 100%;
    margin-top: 4px;
  }

  .back-btn {
    align-self: center;
  }
</style>
