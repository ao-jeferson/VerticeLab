<script>
  // Alertas que passaram da espera: quando começaram, quanto duraram e se foram enviados.
  import { onDestroy } from 'svelte';
  import { BellRing, Trash2 } from 'lucide-svelte';
  import { api } from '../../lib/api.js';
  import { deleteAlerts, duration } from '../../lib/alerts.js';
  import { formatWhen } from '../../lib/versions.js';
  import { me } from '../../lib/live.js';
  import { pageSize } from '../../lib/page-size.js';
  import Loading from '../Loading.svelte';
  import PageSize from '../PageSize.svelte';
  import SelectBar from '../SelectBar.svelte';
  import Collapsible from '../Collapsible.svelte';
  import { countBadge } from '../../lib/collapse.js';

  let size = pageSize('alertas', 10);
  let selected = [];
  let removing = false;
  $: isAdmin = $me.data?.role === 'admin';
  let items = [];
  let more = false;
  let loading = false;
  let error = '';
  let alive = true;
  let turn = 0;
  onDestroy(() => { alive = false; });

  async function load(next = false) {
    const mine = ++turn;
    loading = true;
    try {
      const before = next && items.length ? `&before=${items[items.length - 1].id}` : '';
      const { alerts } = await api(`/api/alerts/history?limit=${size}${before}`);
      if (!alive || mine !== turn) return;
      items = next ? [...items, ...alerts] : alerts;
      more = size > 0 && alerts.length === size;
      error = '';
    } catch (e) {
      if (mine === turn) error = `Não foi possível ler os alertas: ${e.message}`;
    } finally {
      if (mine === turn) loading = false;
    }
  }

  // Sem ids, exclui o histórico inteiro, inclusive o que ainda não apareceu na tela.
  async function remove(ids) {
    if (!ids && !confirm('Excluir todos os alertas do histórico? Não dá para desfazer.')) return;
    removing = true;
    try {
      await deleteAlerts(ids ? { ids } : { all: true });
      selected = selected.filter((id) => ids && !ids.includes(id));
      await load();
    } catch (e) {
      error = `Não foi possível excluir: ${e.message}`;
    } finally {
      removing = false;
    }
  }
  load();
</script>

<section class="card vl-glass">
  <Collapsible id="historico-alertas" title="Alertas" badge={countBadge(items.length)} hint="Ficam guardados por 90 dias. Um app que cai e volta conta como um alerta só." forceOpen={items.some((a) => !a.ended)}>
    <BellRing size={16} slot="icon" />
    <PageSize slot="actions" list="alertas" bind:value={size} onChange={() => load()} />
  {#if error}<p class="error" role="alert">{error}</p>{/if}
  {#if isAdmin && items.length}<SelectBar ids={items.map((a) => a.id)} bind:selected busy={removing} onDelete={remove} />{/if}
  <ul>
    {#each items as a (a.id)}
      <li>
        {#if isAdmin}<input type="checkbox" aria-label={`Marcar ${a.text}`} value={a.id} bind:group={selected} disabled={removing} />{/if}
        <span class="vl-badge" class:vl-badge-red={!a.ended}>{a.ended ? 'Resolvido' : 'Aberto'}</span>
        <span class="detail">{a.text}</span>
        <small>{formatWhen(a.started)}{a.ended ? ` · durou ${duration(a.started, a.ended)}` : ''}{a.notified ? ' · avisado' : ''}</small>
        {#if isAdmin}<button type="button" class="vl-icon-btn" title="Excluir" aria-label={`Excluir ${a.text}`} disabled={removing} on:click={() => remove([a.id])}><Trash2 size={14} /></button>{/if}
      </li>
    {/each}
  </ul>
  {#if loading && !items.length}<Loading text="Lendo os alertas…" />
  {:else if !items.length && !error}<p>Nenhum alerta registrado. Os alertas aparecem aqui quando um limite de disco, memória ou temperatura é ultrapassado. Os limites ficam em Configurações → Notificações.</p>{/if}
  {#if more}<button type="button" class="vl-btn vl-btn-sm" disabled={loading} on:click={() => load(true)}>Mostrar mais antigos</button>{/if}
  </Collapsible>
</section>

<style>
  .card { display: flex; flex-direction: column; gap: 14px; padding: 16px; border-radius: var(--vl-radius-lg); }
  .head { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 12px; }
  li input { flex: none; margin: 0; }
  h2 { display: flex; align-items: center; gap: 8px; margin: 0; font-size: 15px; }
  p { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
  .error { color: var(--vl-red); }
  ul { list-style: none; margin: 0; padding: 0; }
  li { display: flex; align-items: center; flex-wrap: wrap; gap: 4px 10px; padding: 9px 0; font-size: 13px; }
  li + li { border-top: 1px solid var(--vl-border); }
  .vl-badge { flex: none; }
  .detail { flex: 1 1 200px; min-width: 0; overflow-wrap: anywhere; }
  small { font-size: 12px; color: var(--vl-text-muted); }
  .vl-btn { align-self: center; }
</style>
