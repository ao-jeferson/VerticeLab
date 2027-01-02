<script>
  // Instalar simples (redesenho 02/01/2027): 3 decisões visíveis — endereço,
  // quem entra e backup diário — com os padrões à mostra. O resto mora no
  // avançado recolhido da tela da Loja; o payload continua o mesmo de sempre.
  import { t } from '../lib/i18n.js';
  import { storageRoot } from '../lib/store-install.js';
  export let app;
  export let form; // vinculado com bind: na Loja
  export let domain = '';
  export let byIp = false;
  export let noAuthelia = false;
  export let host = '';
  export let errors = {}; // field -> mensagem, da validação da Loja
  export let onBackupTouch = () => {};

  const RESTART_KEYS = {
    'unless-stopped': 'st.adv.restartUnless',
    always: 'st.adv.restartAlways',
    'on-failure': 'st.adv.restartOnFailure',
    no: 'st.adv.restartNever',
  };
  $: restartLabel = $t(RESTART_KEYS[form.options?.restart] ?? 'st.adv.restartUnless');
  $: networkLabel = form.options?.network === 'host' ? $t('st.adv.networkHost') : form.options?.network || 'proxy';
  $: defaults = [
    form.image && $t('st.simple.defaultImage').replace('{image}', form.image),
    form.port && $t('st.simple.defaultPort').replace('{port}', form.port),
    $t('st.simple.defaultData').replace('{path}', `${storageRoot(form.data_volume)}/${app.id}`),
    $t('st.simple.defaultRestart').replace('{mode}', restartLabel),
    $t('st.simple.defaultNetwork').replace('{network}', networkLabel),
    form.server && $t('st.simple.defaultServer').replace('{server}', form.server),
    form.with_postgres && $t('st.simple.defaultPostgres'),
    form.with_redis && $t('st.simple.defaultRedis'),
    form.ai?.enabled && $t('st.simple.defaultAi'),
  ].filter(Boolean);

  // Reatribui o form para a Loja recalcular o payload a cada tecla/escolha.
  const set = (patch) => (form = { ...form, ...patch });
  const setHostPort = (value) => (form = { ...form, options: { ...form.options, host_port: value } });
  const setBackup = (daily) => { onBackupTouch(); set({ backup_daily: daily }); };
</script>

<div class="simple">
  <p class="intro">{$t('st.simple.intro')}</p>

  {#if byIp}
    <div class="field">
      <label for="st-simple-host-port">{$t('st.simple.addressByIp')}</label>
      <input id="st-simple-host-port" class="vl-input" type="number" min="1" max="65535" placeholder={$t('store.auto')}
        data-field="hostPort" aria-invalid={!!errors.hostPort} aria-describedby={errors.hostPort ? 'st-simple-host-port-err' : undefined}
        value={form.options.host_port ?? ''} on:input={(e) => setHostPort(e.currentTarget.value)} />
      {#if errors.hostPort}<p class="err" id="st-simple-host-port-err" role="alert">{errors.hostPort}</p>
      {:else}<small>{$t('st.simple.addressByIpHint')}</small>{/if}
    </div>
  {:else}
    <div class="field">
      <label for="st-simple-subdomain">{$t('st.simple.address')}</label>
      <span class="address">
        <input id="st-simple-subdomain" class="vl-input" placeholder={app.id} autocapitalize="none" autocomplete="off" spellcheck="false"
          data-field="subdomain" aria-invalid={!!errors.subdomain} aria-describedby={errors.subdomain ? 'st-simple-subdomain-err' : undefined}
          value={form.subdomain} on:input={(e) => set({ subdomain: e.currentTarget.value })} />
        <span class="suffix">.{domain}</span>
      </span>
      {#if errors.subdomain}<p class="err" id="st-simple-subdomain-err" role="alert">{errors.subdomain}</p>
      {:else}<small>{$t('st.simple.addressHint').replace('{host}', host)}</small>{/if}
    </div>
  {/if}

  <fieldset class="field">
    <legend>{$t('st.simple.who')}</legend>
    {#if byIp}
      <p class="hint">{$t('st.simple.whoByIp')}</p>
    {:else}
      <div class="segmented" role="radiogroup" aria-label={$t('st.simple.who')}>
        <label class:active={form.auth_mode === 'auth'}>
          <input type="radio" name="st-simple-who-{app.id}" value="auth" checked={form.auth_mode === 'auth'} on:change={() => set({ auth_mode: 'auth' })} />
          <span><strong>{$t('st.simple.whoOnlyYou')}</strong><small>{$t('st.simple.whoOnlyYouHint')}</small></span>
        </label>
        <label class:active={form.auth_mode === 'public'}>
          <input type="radio" name="st-simple-who-{app.id}" value="public" checked={form.auth_mode === 'public'} on:change={() => set({ auth_mode: 'public' })} />
          <span><strong>{$t('st.simple.whoNoLogin')}</strong><small>{$t('st.simple.whoNoLoginHint')}</small></span>
        </label>
      </div>
      {#if form.auth_mode === 'auth' && noAuthelia}<p class="warn" role="note">{$t('store.autheliaOff')}</p>{/if}
    {/if}
  </fieldset>

  <fieldset class="field">
    <legend>{$t('st.simple.backup')}</legend>
    <div class="segmented" role="radiogroup" aria-label={$t('st.simple.backup')}>
      <label class:active={form.backup_daily}>
        <input type="radio" name="st-simple-backup-{app.id}" checked={form.backup_daily} on:change={() => setBackup(true)} />
        <span><strong>{$t('st.simple.backupOn')}</strong></span>
      </label>
      <label class:active={!form.backup_daily}>
        <input type="radio" name="st-simple-backup-{app.id}" checked={!form.backup_daily} on:change={() => setBackup(false)} />
        <span><strong>{$t('st.simple.backupOff')}</strong></span>
      </label>
    </div>
    <small>{$t('st.simple.backupHint')}</small>
  </fieldset>

  <div class="defaults">
    <span class="defaults-title">{$t('st.simple.defaults')}</span>
    <ul>
      {#each defaults as item}<li>{item}</li>{/each}
    </ul>
  </div>
</div>

<style>
  .simple { display: flex; flex-direction: column; gap: 14px; min-width: 0; }
  .intro { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
  .field { display: flex; flex-direction: column; gap: 6px; margin: 0; padding: 0; border: 0; min-width: 0; }
  .field > label, legend { font-size: 14px; font-weight: 600; padding: 0; }
  small, .hint { font-size: 13px; color: var(--vl-text-muted); margin: 0; overflow-wrap: anywhere; }
  .err { margin: 0; font-size: 13px; color: var(--vl-red); }
  .warn { margin: 0; font-size: 13px; color: var(--vl-amber); }
  .address { display: flex; align-items: center; gap: 6px; min-width: 0; }
  .address input { flex: 1; min-width: 0; }
  .suffix { flex: none; font-size: 13px; color: var(--vl-text-muted); overflow-wrap: anywhere; }
  .segmented { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 200px), 1fr)); gap: 8px; }
  .segmented label {
    display: flex; align-items: center; gap: 10px; min-height: 44px;
    padding: 10px 12px; border: 1px solid var(--vl-border); border-radius: 10px; cursor: pointer;
  }
  .segmented label.active { border-color: var(--vl-accent); background: var(--vl-accent-soft); }
  .segmented input { flex: none; }
  .segmented span { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
  .segmented strong { font-size: 14px; }
  .defaults { display: flex; flex-direction: column; gap: 6px; }
  .defaults-title { font-size: 12px; font-weight: 600; letter-spacing: .04em; text-transform: uppercase; color: var(--vl-text-muted); }
  .defaults ul { display: flex; flex-wrap: wrap; gap: 6px; list-style: none; margin: 0; padding: 0; }
  .defaults li {
    font-size: 12px; color: var(--vl-text-muted); padding: 4px 10px;
    border: 1px solid var(--vl-border); border-radius: 999px; overflow-wrap: anywhere;
  }
</style>
