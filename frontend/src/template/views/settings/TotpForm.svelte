<script>
  import { onMount } from 'svelte';
  import { t } from '../../../lib/i18n.js';
  import { ShieldCheck } from 'lucide-svelte';
  import { api, apiPost } from '../../../lib/api.js';
  import Loading from '../../../components/Loading.svelte';
  import QRCode from 'qrcode';

  // Segundo fator opcional, desligado por padrão. Ligar: QR code (gerado no navegador, nada sai do aparelho)
  // ou chave manual recolhida + código + códigos de recuperação (uma vez).
  let enabled = null;
  let busy = false;
  let error = '';
  let step = 'idle'; // idle | setup | codes | disable
  let secret = '';
  let uri = '';
  let code = '';
  let password = '';
  let recovery = [];
  let qrSvg = '';
  let qrError = false;

  onMount(async () => {
    try {
      enabled = !!(await api('/api/auth/totp'))?.enabled;
    } catch (e) {
      error = e.message;
    }
  });

  async function startSetup() {
    error = ''; busy = true;
    try {
      const r = await apiPost('/api/auth/totp/setup', {});
      secret = r.secret; uri = r.uri; code = ''; step = 'setup';
      // QR do endereço otpauth, gerado aqui mesmo: o segredo não vai para serviço nenhum.
      qrSvg = ''; qrError = false;
      try {
        qrSvg = await QRCode.toString(uri, { type: 'svg', margin: 1, width: 208, errorCorrectionLevel: 'M' });
      } catch { qrError = true; }
    } catch (e) { error = e.message; }
    busy = false;
  }

  async function confirmSetup() {
    error = ''; busy = true;
    try {
      const r = await apiPost('/api/auth/totp/enable', { code: code.trim() });
      recovery = r.recovery_codes || [];
      enabled = true; code = ''; secret = ''; uri = ''; qrSvg = ''; qrError = false;
      step = 'codes';
    } catch (e) { error = e.message; }
    busy = false;
  }

  // Os códigos aparecem uma vez: depois de guardados, somem da tela.
  function codesSaved() {
    recovery = [];
    step = 'idle';
  }

  async function disable() {
    error = ''; busy = true;
    try {
      await apiPost('/api/auth/totp/disable', { password });
      enabled = false; password = ''; step = 'idle';
    } catch (e) { error = e.message; }
    busy = false;
  }

  function cancel() {
    step = 'idle'; error = ''; code = ''; password = ''; secret = ''; uri = ''; qrSvg = ''; qrError = false;
  }
</script>

<div class="totp">
  <h4><ShieldCheck size={14} /> {$t('totp.title')}</h4>

  {#if enabled === null}
    <p class="muted"><Loading inline /></p>
  {:else if step === 'idle'}
    <p class="muted">{enabled ? $t('totp.onText') : $t('totp.offText')}</p>
    {#if enabled}
      <button class="vl-btn" disabled={busy} on:click={() => (step = 'disable')}>{$t('totp.disableBtn')}</button>
    {:else}
      <button class="vl-btn vl-btn-primary" disabled={busy} on:click={startSetup}>{$t('totp.enableBtn')}</button>
    {/if}
  {:else if step === 'setup'}
    <p class="muted">{$t('totp.setupText')}</p>
    {#if qrSvg}
      <div class="qr" role="img" aria-label={$t('totp.qrAlt')}>{@html qrSvg}</div>
    {:else if qrError}
      <p class="msg error" role="alert">{$t('totp.qrError')}</p>
    {/if}
    <details>
      <summary class="muted">{$t('totp.keyLabel')}</summary>
      <code class="key">{secret}</code>
      <p class="key-label">{$t('totp.uriLabel')}</p>
      <code class="uri">{uri}</code>
    </details>
    <form on:submit|preventDefault={confirmSetup}>
      <label>{$t('totp.codeLabel')} <input class="vl-input" type="text" inputmode="numeric" autocomplete="one-time-code" bind:value={code} disabled={busy} required /></label>
      {#if error}<p class="msg error" role="alert">{error}</p>{/if}
      <div class="actions">
        <button class="vl-btn vl-btn-primary" disabled={busy}>{#if busy}<Loading inline />{:else}{$t('totp.confirmBtn')}{/if}</button>
        <button type="button" class="vl-btn" disabled={busy} on:click={cancel}>{$t('totp.cancel')}</button>
      </div>
    </form>
  {:else if step === 'codes'}
    <p class="msg warn" role="status">{$t('totp.codesText')}</p>
    <ul class="codes">
      {#each recovery as c}<li><code>{c}</code></li>{/each}
    </ul>
    <button class="vl-btn vl-btn-primary" on:click={codesSaved}>{$t('totp.codesSaved')}</button>
  {:else if step === 'disable'}
    <p class="muted">{$t('totp.disableText')}</p>
    <form on:submit|preventDefault={disable}>
      <label>{$t('totp.passwordLabel')} <input class="vl-input" type="password" autocomplete="current-password" bind:value={password} disabled={busy} required /></label>
      {#if error}<p class="msg error" role="alert">{error}</p>{/if}
      <div class="actions">
        <button class="vl-btn vl-btn-danger" disabled={busy}>{#if busy}<Loading inline />{:else}{$t('totp.disableConfirm')}{/if}</button>
        <button type="button" class="vl-btn" disabled={busy} on:click={cancel}>{$t('totp.cancel')}</button>
      </div>
    </form>
  {/if}

  {#if error && step === 'idle'}<p class="msg error" role="alert">{error}</p>{/if}
</div>

<style>
  .totp { display: flex; flex-direction: column; gap: 10px; margin-top: 8px; }
  h4 { margin: 0; display: flex; align-items: center; gap: 6px; font-size: 14px; }
  p { margin: 0; }
  .muted { font-size: 13px; color: var(--vl-text-muted); }
  .key-label { font-size: 13px; margin-top: 8px; }
  /* Fundo branco e margem de silêncio: é o que o leitor do app autenticador espera, também no tema escuro. */
  .qr { width: min(208px, 100%); background: #fff; padding: 8px; border-radius: 10px; }
  .qr :global(svg) { display: block; width: 100%; height: auto; }
  details summary { cursor: pointer; font-size: 13px; }
  details .key { display: block; margin-top: 6px; }
  .key, .uri { font-family: var(--vl-mono, monospace); font-size: 14px; overflow-wrap: anywhere; user-select: all; }
  .uri { font-size: 12px; display: block; margin-top: 6px; }
  form { display: flex; flex-direction: column; gap: 10px; width: min(360px, 100%); }
  label { display: flex; flex-direction: column; gap: 6px; font-size: 13px; color: var(--vl-text-muted); }
  .codes { list-style: none; padding: 0; margin: 0; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px; }
  .codes code { font-family: var(--vl-mono, monospace); font-size: 14px; user-select: all; }
  .msg { font-size: 13px; overflow-wrap: anywhere; }
  .msg.warn { color: var(--vl-amber); }
  .msg.error { color: var(--vl-red); }
  .actions { display: flex; flex-wrap: wrap; gap: 8px; }
  button { align-self: flex-start; }
</style>
