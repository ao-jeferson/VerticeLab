<script>
  import { onMount } from 'svelte';
  import { ShieldCheck, RefreshCw } from 'lucide-svelte';
  import { api } from '../../../lib/api.js';
  import { dateText } from '../../../lib/release-notes.js';
  import Loading from '../../../components/Loading.svelte';
  import { installedApps } from '../../../lib/live.js';
  import { appOfContainer } from '../../../lib/apps.js';

  // Mesmo nome que a tela de apps mostra; sem app instalado, vale o nome do container, e 'sistema' para o SO.
  const donoText = (dono, apps) => {
    if (dono === 'sistema') return 'sistema';
    return appOfContainer(apps ?? [], dono)?.name ?? dono;
  };

  let data = null;
  let loading = true;
  let failure = '';

  async function load() {
    loading = true;
    failure = '';
    try { data = await api('/api/host/certificados-portas'); }
    catch (e) { failure = e.message; }
    finally { loading = false; }
  }

  function aviso(dias) {
    if (dias < 0) return 'vencido';
    if (dias <= 15) return `vence em ${dias} dia${dias === 1 ? '' : 's'}`;
    return '';
  }

  onMount(load);
</script>

<div class="panel vl-glass">
  <div class="panel-head"><h3><ShieldCheck size={16} /> Certificados e portas</h3></div>
  <p class="muted">Só leitura: nada aqui muda o servidor.</p>
  {#if loading && !data}
    <Loading text="Lendo certificados e portas…" />
  {:else if failure && !data}
    <p class="msg-error" role="alert">{failure}</p>
    <div class="row"><button class="vl-btn" on:click={load}>Tentar de novo</button></div>
  {:else if data}
    <h4>Certificados do Traefik</h4>
    {#if !data.certificados.arquivo}
      <p class="muted">Nenhum certificado emitido ainda. Aparecem aqui depois que um app com domínio recebe o certificado.</p>
    {:else if !data.certificados.itens.length}
      <p class="muted">O arquivo existe, mas não tem certificado válido para ler.</p>
    {:else}
      <ul class="lista">
        {#each data.certificados.itens as c (c.dominios[0] + c.valido_ate)}
          <li>
            <strong>{c.dominios.join(', ')}</strong>
            <span class="muted"> · válido até {dateText(c.valido_ate)}</span>
            {#if aviso(c.dias_restantes)}<span class="msg-warn"> · {aviso(c.dias_restantes)}</span>{/if}
          </li>
        {/each}
      </ul>
    {/if}
    <h4>Portas em escuta no servidor</h4>
    {#if data.portas.length}
      <div class="portas">
        {#each data.donos ?? data.portas.map((porta) => ({ porta, dono: 'sistema' })) as p (p.porta)}
          <span class="porta">
            <strong>{p.porta}</strong>
            <span class="dono" class:sistema={p.dono === 'sistema'}>{donoText(p.dono, $installedApps.data)}</span>
          </span>
        {/each}
      </div>
    {:else}
      <p class="muted">Nenhuma porta encontrada.</p>
    {/if}
    <div class="row">
      <button class="vl-btn vl-btn-sm" disabled={loading} on:click={load}><RefreshCw size={14} /> Atualizar</button>
    </div>
  {/if}
</div>

<style>
  h4 { margin: 0.5rem 0 0.25rem; font-size: 14px; }
  .lista { margin: 0; padding-left: 1.2rem; display: flex; flex-direction: column; gap: 4px; overflow-wrap: anywhere; }
  .portas { display: flex; flex-wrap: wrap; gap: 6px; }
  .porta { display: inline-flex; align-items: center; gap: 6px; font-size: 13px; padding: 4px 10px; border-radius: 8px; background: var(--vl-inset); border: 1px solid var(--vl-border); min-width: 0; max-width: 100%; }
  .porta strong { font-family: ui-monospace, monospace; font-weight: 600; }
  .dono { color: var(--vl-text-muted); overflow-wrap: anywhere; }
  .dono.sistema { font-style: italic; }
  .muted { font-size: 13px; color: var(--vl-text-muted); margin: 0; }
  .msg-warn { color: var(--vl-amber); }
  .row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
</style>
