<script>
  import { t } from '../../lib/i18n.js';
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
  // Segundo fator: o servidor devolve um pedido pendente; o código entra na etapa seguinte.
  let pending = '';
  let code = '';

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
      const r = await apiPost('/api/auth/login', { username: username.trim(), password });
      password = '';
      if (r?.status === 'totp_required' && r.pending) {
        pending = r.pending;
        code = '';
        return;
      }
      dispatch('login');
    } catch (e) {
      error = $t('login.invalid');
    } finally {
      busy = false;
    }
  }

  // Segunda etapa: código do app de autenticação ou código de recuperação.
  async function handleCode() {
    error = '';
    busy = true;
    try {
      await apiPost('/api/auth/login/totp', { pending, code: code.trim() });
      code = '';
      pending = '';
      dispatch('login');
    } catch (e) {
      // Pedido expirado ou já usado: volta ao início, para entrar de novo com a senha.
      error = $t('login.totpExpired');
      if (e?.status === 401) { pending = ''; code = ''; }
      else error = e?.message || $t('login.invalid');
    } finally {
      busy = false;
    }
  }

  function backToStart() {
    pending = '';
    code = '';
    error = '';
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
        <p>{$t('login.subtitle')}</p>
      </div>
    </div>

    {#if resuming}
      <div class="resume-note">
        <p>{$t('login.setupIncomplete')}</p>
        <details>
          <summary>{$t('login.noAccount')}</summary>
          <p>{$t('login.restartHelp')}</p>
          <code>docker exec verticelab-ui python -c "import auth; auth.reset_store()" && docker restart verticelab-ui</code>
        </details>
      </div>
    {/if}

    {#if pending}
    <form class="login-form" on:submit|preventDefault={handleCode}>
      <p class="login-hint">{$t('login.totpHint')}</p>
      <div class="field">
        <label for="login-code">{$t('login.totpCode')}</label>
        <input id="login-code" class="vl-input" type="text" inputmode="text" autocomplete="one-time-code" bind:value={code} disabled={busy} required />
      </div>
      {#if error}<p role="alert" class="login-error">{error}</p>{/if}
      <button type="submit" class="vl-btn vl-btn-primary vl-btn-lg full-btn" disabled={busy}>{$t('login.totpSubmit')}</button>
      <button type="button" class="link-plain" disabled={busy} on:click={backToStart}>{$t('login.totpBack')}</button>
    </form>
    {:else}
    <form class="login-form" on:submit|preventDefault={handleLogin}>
      <label class="field">
        <span>{$t('login.user')}</span>
        <div class="input-icon">
          <User size={16} />
          <input class="vl-input" type="text" bind:value={username} placeholder="admin" />
        </div>
      </label>

      <label class="field">
        <span>{$t('login.password')}</span>
        <div class="input-icon">
          <Lock size={16} />
          <input class="vl-input" type="password" bind:value={password} placeholder="••••••••" />
        </div>
      </label>

      <div class="login-opts">
        <label class="check-row">
          <input type="checkbox" bind:checked={remember} />
          <span>{$t('login.remember')}</span>
        </label>
        <button class="link-plain" type="button" on:click={() => (recovering = true)}>{$t('login.forgot')}</button>
      </div>


      {#if error}<p role="alert" class="login-error">{error}</p>{/if}

      <button type="submit" class="vl-btn vl-btn-primary vl-btn-lg full-btn" disabled={busy}>
        {#if busy}<Loading inline text={$t('login.signingIn')} />{:else}<LogIn size={16} /> {$t('login.submit')}{/if}
      </button>
    </form>
    {/if}
    {#if panelUrl}<p class="domain">{$t('login.httpsAlso')} <a href={panelUrl}>{panelUrl.replace('https://', '')}</a>.</p>{/if}
    <VersionTag />
  </div>
</div>
{/if}

<style>
  .link-plain { background: none; border: 0; padding: 0; font: inherit; color: var(--vl-accent-text); cursor: pointer; }
  .forgot-note { font-size: 13px; color: var(--vl-text-muted); margin: 8px 0 0; }
  .domain { margin: 0; font-size: 13px; text-align: center; color: var(--vl-text-muted); overflow-wrap: anywhere; }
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
    border-radius: 10px;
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
    font-size: 13px;
    color: var(--vl-text-muted);
  }

  .login-form {
    display: flex;
    flex-direction: column;
    gap: 14px;
  }

  .field span {
    display: block;
    font-size: 13px;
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
    font-size: 13px;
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
