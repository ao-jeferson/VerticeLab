<script>
  import { onMount } from 'svelte';
  import { ShieldCheck, RefreshCw, Search } from 'lucide-svelte';
  import { api } from '../../../lib/api.js';
  import { dateText } from '../../../lib/release-notes.js';
  import Loading from '../../../components/Loading.svelte';
  import { installedApps } from '../../../lib/live.js';
  import { appOfContainer } from '../../../lib/apps.js';
  import { filterPorts, ownerName, exposureKey } from '../../../lib/ports.js';
  import { t } from '../../../lib/i18n.js';
  import Collapsible from '../../../components/Collapsible.svelte';
  import { countBadge, searchForcesOpen } from '../../../lib/collapse.js';

  let data = null;
  let loading = true;
  let failure = '';
  let query = '';

  async function load() {
    loading = true;
    failure = '';
    try { data = await api('/api/host/certificados-portas'); }
    catch (e) { failure = e.message; }
    finally { loading = false; }
  }

  function aviso(dias) {
    if (dias < 0) return $t('certs.expired');
    if (dias <= 15) return `${$t('certs.expiresIn')} ${dias} ${$t(dias === 1 ? 'certs.day' : 'certs.days')}`;
    return '';
  }

  // Lista detalhada nova; painel antigo sem `escuta` cai nos donos simples.
  $: escuta = data?.escuta ?? (data?.donos ?? []).map((d) => ({
    porta: d.porta, protocolo: 'tcp', endereco: '', exposicao: 'todas',
    container: d.dono && d.dono !== 'sistema' ? d.dono : '', processo: '',
    servico_conhecido: '', porta_interna: null, pid: null,
  }));
  $: visiveis = filterPorts(escuta, query);
  $: appNameOf = (container) => appOfContainer($installedApps.data ?? [], container)?.name ?? null;

  onMount(load);
</script>

<div class="panel vl-glass">
  <div class="panel-head"><h3><ShieldCheck size={16} /> {$t('certs.title')}</h3></div>
  <p class="muted">{$t('certs.readOnly')}</p>
  {#if loading && !data}
    <Loading text={$t('certs.loading')} />
  {:else if failure && !data}
    <p class="msg-error" role="alert">{failure}</p>
    <div class="row"><button class="vl-btn" on:click={load}>{$t('certs.retry')}</button></div>
  {:else if data}
    <Collapsible id="certs-lista" title={$t('certs.traefik')} badge={countBadge(data.certificados.itens.length)} forceOpen={data.certificados.itens.some((c) => c.dias_restantes <= 15)}>
    {#if !data.certificados.arquivo}
      <p class="muted">{$t('certs.none')}</p>
    {:else if !data.certificados.itens.length}
      <p class="muted">{$t('certs.unreadable')}</p>
    {:else}
      <ul class="lista">
        {#each data.certificados.itens as c (c.dominios[0] + c.valido_ate)}
          <li>
            <strong>{c.dominios.join(', ')}</strong>
            <span class="muted"> · {$t('certs.validUntil')} {dateText(c.valido_ate)}</span>
            {#if aviso(c.dias_restantes)}<span class="msg-warn"> · {aviso(c.dias_restantes)}</span>{/if}
          </li>
        {/each}
      </ul>
    {/if}
    </Collapsible>
    <Collapsible id="certs-portas" title={$t('certs.ports')} badge={countBadge(visiveis.length, escuta.length)} forceOpen={searchForcesOpen(query)}>
    {#if escuta.length}
      <label class="busca">
        <Search size={14} />
        <input type="search" bind:value={query} placeholder={$t('certs.search')} aria-label={$t('certs.search')} />
      </label>
      <div class="tabela-wrap">
        <table class="portas">
          <thead>
            <tr>
              <th>{$t('certs.col.port')}</th>
              <th>{$t('certs.col.owner')}</th>
              <th>{$t('certs.col.address')}</th>
              <th>{$t('certs.col.exposure')}</th>
            </tr>
          </thead>
          <tbody>
            {#each visiveis as p (p.protocolo + p.endereco + p.porta)}
              <tr>
                <td class="porta"><strong>{p.porta}</strong><span class="proto">{p.protocolo.toUpperCase()}</span></td>
                <td class="dono">
                  {#if ownerName(p, appNameOf)}
                    <strong>{ownerName(p, appNameOf)}</strong>
                    {#if p.container && p.processo}<span class="detalhe">{$t('certs.process')} {p.processo}{p.pid ? ` · PID ${p.pid}` : ''}</span>
                    {:else if p.processo && p.pid}<span class="detalhe">PID {p.pid}</span>{/if}
                    {#if p.porta_interna && p.porta_interna !== p.porta}<span class="detalhe">{$t('certs.internalPort')} {p.porta_interna}</span>{/if}
                  {:else}
                    <span class="nao-id">{$t('certs.unidentified')}</span>
                  {/if}
                  {#if p.servico_conhecido}<span class="detalhe">{$t('certs.knownService')}: {p.servico_conhecido}</span>{/if}
                </td>
                <td class="endereco">{p.endereco || '—'}</td>
                <td class="exposicao">{$t(exposureKey(p))}</td>
              </tr>
            {/each}
          </tbody>
        </table>
      </div>
    {:else}
      <p class="muted">{$t('certs.portsEmpty')}</p>
    {/if}
    </Collapsible>
    <div class="row">
      <button class="vl-btn vl-btn-sm" disabled={loading} on:click={load}><RefreshCw size={14} /> {$t('certs.refresh')}</button>
    </div>
  {/if}
</div>

<style>
  h4 { margin: 0.5rem 0 0.25rem; font-size: 14px; }
  .lista { margin: 0; padding-left: 1.2rem; display: flex; flex-direction: column; gap: 4px; overflow-wrap: anywhere; }
  .busca { display: flex; align-items: center; gap: 6px; margin: 4px 0 8px; padding: 0 10px; min-height: 44px; border: 1px solid var(--vl-border); border-radius: 8px; background: var(--vl-inset); color: var(--vl-text-muted); }
  .busca input { flex: 1; min-width: 0; border: 0; background: transparent; color: inherit; font: inherit; font-size: 16px; outline: none; }
  .tabela-wrap { overflow-x: auto; }
  table.portas { width: 100%; border-collapse: collapse; font-size: 13px; }
  .portas th { text-align: left; font-weight: 600; color: var(--vl-text-muted); padding: 6px 8px; border-bottom: 1px solid var(--vl-border); white-space: nowrap; }
  .portas td { padding: 7px 8px; border-bottom: 1px solid var(--vl-border); vertical-align: top; }
  .portas tr:last-child td { border-bottom: 0; }
  .porta { white-space: nowrap; font-family: ui-monospace, monospace; }
  .porta strong { font-weight: 600; }
  .proto { margin-left: 6px; font-size: 11px; color: var(--vl-text-muted); }
  .dono strong { overflow-wrap: anywhere; }
  .detalhe { display: block; color: var(--vl-text-muted); font-size: 12px; overflow-wrap: anywhere; }
  .nao-id { color: var(--vl-text-muted); font-style: italic; }
  .endereco { font-family: ui-monospace, monospace; overflow-wrap: anywhere; }
  .exposicao { color: var(--vl-text-muted); }
  .muted { font-size: 13px; color: var(--vl-text-muted); margin: 0; }
  .msg-warn { color: var(--vl-amber); }
  .row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin-top: 8px; }
</style>
