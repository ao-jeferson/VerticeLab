<script>
  // Configuração do app em formulário: o mesmo formulário da Loja, aberto com o que está no Git.
  // Conferir e publicar usam as rotas da Loja (/api/publish/preview e /api/publish), sem caminho novo.
  import { onMount } from 'svelte';
  import { api, apiPost } from '../../lib/api.js';
  import { containers } from '../../lib/live.js';
  import { installFromPublished, installPayload, missingRequired } from '../../lib/store-install.js';
  import InstallAdvanced from '../InstallAdvanced.svelte';
  import AiInstall from '../AiInstall.svelte';
  import { t } from '../../lib/i18n.js';
  import InstallRows from '../InstallRows.svelte';
  import Loading from '../Loading.svelte';
  export let app;

  let form = null, published = false, loading = true, error = '', aiCatalog = {};
  let busy = '', message = '', failed = false;
  let check = null, checkedKey = '';

  // Tudo que muda o arquivo. Se o formulário mudou depois da conferência, ela não vale mais.
  $: key = form ? JSON.stringify(installPayload(app, { ...form, accept_data_loss: false, accept_risks: false, accept_image: false }, null, '')) : '';
  $: fresh = check !== null && checkedKey === key;
  $: missing = form ? missingRequired(app, form, published) : [];
  $: hasDomain = app.links.some((c) => /^https:\/\/[^:/]+(\/|$)/.test(c.url));
  $: needsDataAck = check?.data_warning != null;
  $: needsRiskAck = (check?.risks?.length ?? 0) > 0;
  $: needsImageAck = (check?.images ?? []).some((i) => i.state === 'missing');
  $: ackOk = (!needsDataAck || form.accept_data_loss) && (!needsRiskAck || form.accept_risks) && (!needsImageAck || form.accept_image);
  $: canPublish = fresh && check.errors.length === 0 && ackOk && missing.length === 0 && !busy;

  onMount(load);

  async function load() {
    loading = true; error = '';
    try {
      const r = await api(`/api/apps/${encodeURIComponent(app.id)}/options`);
      aiCatalog = r.ai_catalog ?? r.current?.ai_catalog ?? {};
      if (r.current) { form = installFromPublished({ ...app, ai: aiCatalog, defaults: r.defaults ?? r.current.defaults ?? {} }, r.current); published = true; }
      else { error = $t('ap.config.noForm'); }
    } catch (e) { error = $t('ap.config.readError').replace('{error}', e.message); }
    loading = false;
  }

  async function review() {
    busy = 'check'; message = ''; failed = false;
    const sent = key;
    try {
      const r = await apiPost('/api/publish/preview', JSON.parse(sent));
      check = { errors: r.errors ?? [], warnings: r.warnings ?? [], images: r.images ?? [], risks: r.risks ?? [], data_warning: r.data_warning ?? null };
      checkedKey = sent;
      form.accept_data_loss = form.accept_risks = form.accept_image = false;
    } catch (e) { message = e.message; failed = true; }
    busy = '';
  }

  async function publish() {
    busy = 'publish'; message = ''; failed = false;
    try {
      const body = {
        ...JSON.parse(checkedKey),
        accept_data_loss: form.accept_data_loss,
        accept_risks: form.accept_risks,
        accept_image: form.accept_image,
      };
      const r = await apiPost('/api/publish', body);
      message = r.message || $t('ap.common.published').replace('{name}', app.id);
      check = null; checkedKey = '';
      containers.refresh();
    } catch (e) { message = e.message; failed = true; }
    busy = '';
  }
</script>

{#if loading}
  <Loading inline text={$t('ap.config.loading')} />
{:else if error}
  <p class="failed" role="alert">{error}</p>
{:else if form}
  <form class="cfg" on:submit|preventDefault={review}>
    <label>{$t('ap.overview.image')}<input class="vl-input" bind:value={form.image} autocapitalize="none" spellcheck="false" /></label>
    <label>{$t('ap.config.internalPort')}<input class="vl-input" type="number" min="1" max="65535" bind:value={form.port} /></label>
    <label>{$t('ap.tab.access')}
      <select class="vl-select" bind:value={form.auth_mode}>
        <option value="auth">{$t('ap.config.withLogin')}</option>
        <option value="public">{$t('ap.config.withoutLogin')}</option>
      </select>
    </label>
    <label class="check"><input type="checkbox" bind:checked={form.rate_limit} /> {$t('ap.config.rateLimit')}</label>
    <AiInstall ai={aiCatalog} bind:form={form.ai} published={published} />
    <label>{$t('ap.config.dataFolders')}
      <textarea class="vl-input" rows="3" bind:value={form.volumes} spellcheck="false"></textarea>
    </label>

    <InstallRows title={$t('ap.config.varsTitle')} hint={$t('ap.config.varsHint')} add={$t('ap.config.varsAdd')} blank={{ name: '', value: '', secret: false }} bind:rows={form.options.env} let:i>
      <input class="vl-input" placeholder={$t('ap.config.varNamePlaceholder')} aria-label={$t('ap.config.varNameAria')} autocapitalize="none" spellcheck="false" bind:value={form.options.env[i].name} />
      {#if form.options.env[i].secret}
        <input class="vl-input" type="password" placeholder={$t('ap.config.password')} aria-label={$t('ap.config.varValueAria')} autocomplete="new-password" bind:value={form.options.env[i].value} />
      {:else}
        <input class="vl-input" placeholder={$t('ap.config.valuePlaceholder')} aria-label={$t('ap.config.varValueAria')} autocapitalize="none" spellcheck="false" bind:value={form.options.env[i].value} />
      {/if}
      <label><input type="checkbox" bind:checked={form.options.env[i].secret} /> {$t('ap.config.password')}</label>
    </InstallRows>

    <InstallAdvanced bind:options={form.options} port={form.port} {hasDomain} />

    {#if missing.length}<p class="failed">{$t('ap.config.missing').replace('{fields}', missing.join(', '))}</p>{/if}

    <div class="actions">
      <button type="submit" class="vl-btn" disabled={!!busy || missing.length > 0}>
        {#if busy === 'check'}<Loading inline text={$t('ap.common.checking')} />{:else}{$t('ap.common.check')}{/if}
      </button>
    </div>
  </form>

  {#if check}
    {#if check.errors.length}
      <ul class="issues errors" role="alert">{#each check.errors as item}<li>{item.line ? $t('ap.common.line').replace('{line}', item.line) : ''}{item.message}</li>{/each}</ul>
    {/if}
    {#if check.warnings.length}
      <ul class="issues">{#each check.warnings as item}<li>{item.line ? $t('ap.common.line').replace('{line}', item.line) : ''}{item.message}</li>{/each}</ul>
    {/if}
    {#if needsDataAck}
      <label class="check warn"><input type="checkbox" bind:checked={form.accept_data_loss} /> {check.data_warning.message ?? $t('ap.config.dataAckDefault')}</label>
    {/if}
    {#if needsRiskAck}
      <label class="check warn"><input type="checkbox" bind:checked={form.accept_risks} /> {check.risks.join(' ')}</label>
    {/if}
    {#if needsImageAck}
      <label class="check warn"><input type="checkbox" bind:checked={form.accept_image} /> {$t('ap.config.imageAck')}</label>
    {/if}
    {#if check.errors.length === 0 && ackOk && fresh}
      <p class="ok" role="status">{$t('ap.config.ready')}</p>
    {/if}
    <div class="actions">
      <button type="button" class="vl-btn primary" disabled={!canPublish} on:click={publish}>
        {#if busy === 'publish'}<Loading inline text={$t('ap.config.publishing')} />{:else}{$t('ap.config.publish')}{/if}
      </button>
    </div>
  {/if}
  {#if message}<p class:failed role={failed ? 'alert' : 'status'}>{message}</p>{/if}
{/if}

<style>
  form.cfg { display: grid; gap: 12px; }
  label { display: grid; gap: 6px; font-size: 13px; color: var(--vl-muted); }
  label.check { display: flex; align-items: center; gap: 8px; }
  label.warn { color: var(--vl-amber, var(--vl-muted)); }
  textarea.vl-input { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
  .issues { margin: 8px 0; padding-left: 18px; font-size: 13px; }
  .issues.errors { color: var(--vl-red); }
  .ok { color: var(--vl-green); font-size: 13px; }
  .actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }
  p { margin: 8px 0 0; font-size: 13px; color: var(--vl-green); overflow-wrap: anywhere; }
  p.failed { color: var(--vl-red); }
</style>
