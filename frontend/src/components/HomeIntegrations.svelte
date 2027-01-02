<script>
  // Integrações da Home: login uma vez, muitos widgets. Segredo só no servidor,
  // nunca volta para a tela; vazio ao salvar mantém o segredo guardado.
  import { onMount } from 'svelte';
  import { t } from '../lib/i18n.js';
  import { Check, Plug, Trash2, X } from 'lucide-svelte';
  import { api, apiPost } from '../lib/api.js';
  import { INTEGRATIONS, parseParams, formatParams, suggestIntegration } from '../lib/home-boards.js';
  export let apps = [];
  let open = false; let list = []; let selected = 'jellyfin'; let busy = false; let msg = ''; let error = '';
  let form = { url: '', username: '', secret: '', params: '' };
  $: current = list.find((i) => i.kind === selected);
  $: suggestions = apps.map((a) => ({ app: a, kind: suggestIntegration(a) })).filter((s) => s.kind && !list.find((i) => i.kind === s.kind)?.configured);
  async function load() { try { list = (await api('/api/home-integrations')).integrations ?? []; pick(selected); } catch (e) { error = e.message; } }
  function pick(kind) { selected = kind; const i = list.find((x) => x.kind === kind); form = { url: i?.url ?? '', username: i?.username ?? '', secret: '', params: formatParams(i?.params) }; msg = ''; }
  function suggest(s) { pick(s.kind); form.url = s.app.url || form.url; open = true; }
  const body = () => ({ url: form.url.trim(), username: form.username.trim(), secret: form.secret, params: parseParams(form.params) });
  async function run(fn) { busy = true; error = ''; try { await fn(); } catch (e) { error = e.message; } finally { busy = false; } }
  const testIt = () => run(async () => { const r = await apiPost(`/api/home-integrations/${selected}/test`, body()); msg = r.ok ? $t('hm.integ.testOk').replace('{status}', r.status ?? '—').replace('{message}', r.message) : $t('hm.integ.testFail').replace('{message}', r.message); });
  const save = () => run(async () => { await apiPost(`/api/home-integrations/${selected}`, body(), 'PUT'); form.secret = ''; msg = $t('hm.integ.saved'); await load(); });
  const remove = () => run(async () => { await apiPost(`/api/home-integrations/${selected}`, {}, 'DELETE'); msg = $t('hm.integ.removed'); await load(); });
  onMount(load);
</script>

<div class="head">
  <button type="button" class="vl-btn vl-btn-sm" aria-expanded={open} on:click={() => { open = !open; if (open) load(); }}><Plug size={14} /> {$t('home.integrations')}</button>
  {#each suggestions.slice(0, 3) as s}<button type="button" class="chip" on:click={() => suggest(s)}>{$t('hm.integ.discovered').replace('{name}', s.app.name)}</button>{/each}
</div>
{#if open}
<section class="panel vl-glass" aria-label={$t('hm.integ.panelAria')}>
  <div class="title"><div><h3>{$t('hm.integ.heading')}</h3><p>{$t('hm.integ.sub')}</p></div>
  <button type="button" class="vl-icon-btn" aria-label={$t('hm.integ.closeAria')} on:click={() => (open = false)}><X size={16} /></button></div>
  <div class="rows">
    {#each INTEGRATIONS as [kind, name, login, use]}
      {@const i = list.find((x) => x.kind === kind)}
      <button type="button" class="row" class:sel={selected === kind} on:click={() => pick(kind)}>
        <strong>{name.startsWith('hm.') ? $t(name) : name}</strong><span>{$t(login)}</span><span class="use">{$t(use)}</span>
        <span class="state" class:on={i?.configured}>{i?.configured ? $t('hm.integ.configured') : $t('hm.integ.notConfigured')}</span>
      </button>
    {/each}
  </div>
  <form on:submit|preventDefault={save}>
    <label>{$t('hm.integ.address')}<input class="vl-input" type="url" required maxlength="500" placeholder={$t('hm.integ.addressPlaceholder')} bind:value={form.url} /></label>
    <label>{$t('hm.integ.user')}<input class="vl-input" maxlength="200" autocomplete="off" bind:value={form.username} /></label>
    <label>{$t('hm.integ.secretLabel')}<input class="vl-input" type="password" maxlength="2000" autocomplete="new-password" placeholder={current?.hasSecret ? $t('hm.integ.secretKept') : ''} bind:value={form.secret} /></label>
    <label>{$t('hm.integ.params')}<textarea class="vl-input" rows="2" bind:value={form.params}></textarea></label>
    <div class="actions">
      <button type="button" class="vl-btn" disabled={busy || !form.url.trim()} on:click={testIt}>{$t('hm.integ.testBeforeSave')}</button>
      <button type="submit" class="vl-btn vl-btn-primary" disabled={busy || !form.url.trim()}><Check size={14} /> {$t('common.save')}</button>
      {#if current?.configured}<button type="button" class="vl-btn" disabled={busy} on:click={remove}><Trash2 size={14} /> {$t('hm.remove')}</button>{/if}
    </div>
  </form>
  {#if msg}<p role="status">{msg}</p>{/if}{#if error}<p class="error" role="alert">{error}</p>{/if}
</section>
{/if}
<style>
.head{display:flex;gap:8px;flex-wrap:wrap;align-items:center}.chip{min-height:36px;padding:6px 11px;border:1px solid var(--vl-border);border-radius:999px;background:var(--vl-surface);color:var(--vl-text);font:inherit;font-size:13px;cursor:pointer}
.panel{padding:16px;border-radius: 10px;display:flex;flex-direction:column;gap:12px;animation:vl-in .25s ease}
.title{display:flex;justify-content:space-between;gap:12px}.title h3{margin:0;font-size:16px}.title p{margin:3px 0 0;color:var(--vl-text-muted);font-size:13px}
.rows{display:flex;flex-direction:column;gap:6px}.row{display:grid;grid-template-columns:1.2fr 1.4fr 1.4fr auto;gap:10px;align-items:center;text-align:left;padding:11px 13px;border:1px solid var(--vl-border);border-radius: 10px;background:var(--vl-surface);color:var(--vl-text);font:inherit;font-size:13px;cursor:pointer;min-height:44px}
.row.sel{border-color:var(--vl-accent)}.row span{color:var(--vl-text-muted)}.row .use{color:var(--vl-green,#4ade80)}.state.on{color:var(--vl-green,#4ade80)}
form{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(220px,100%),1fr));gap:10px}label{display:flex;flex-direction:column;gap:5px;font-size:13px;color:var(--vl-text-muted)}
.actions{display:flex;gap:8px;flex-wrap:wrap;align-items:end}.error{color:var(--vl-red)}p{margin:0;font-size:13px}
@media(max-width:700px){.row{grid-template-columns:1fr auto}.row span{display:none}.row .state{display:block}}
@keyframes vl-in{from{opacity:0;transform:translateY(4px)}to{opacity:1}}
@media(prefers-reduced-motion:reduce){.panel{animation:none}}
</style>
