<script>
  import { t } from '../../../lib/i18n.js';
  // Configurações > Widgets: mostra os widgets da conta e deixa subir, descer, remover e adicionar.
  // A lista é a mesma de WidgetsDialog (widgets do Início), só que em tela de Configurações.
  import { ArrowDown, ArrowUp, CloudSun, Container, Plus, StickyNote, Trash2 } from 'lucide-svelte';
  import { apiPost } from '../../../lib/api.js';
  import { widgets } from '../../../lib/live.js';
  import { widgetsDialog } from '../../store.js';

  export let onError = () => {};

  let busy = false;
  // A leitura periódica zera data quando falha: a lista continua na tela.
  let list = [];
  $: if ($widgets.data) list = $widgets.data.widgets;
  $: full = list.length >= ($widgets.data?.max_items ?? Infinity);

  const KIND_KEYS = { weather: 'cfg.widgets.kind.weather', notes: 'cfg.widgets.kind.notes', tasks: 'cfg.widgets.kind.tasks', pomodoro: 'cfg.widgets.kind.pomodoro', alerts: 'cfg.widgets.kind.alerts', rates: 'cfg.widgets.kind.rates', clock: 'cfg.widgets.kind.clock', countdown: 'cfg.widgets.kind.countdown', vikunja: 'cfg.widgets.kind.vikunja', status: 'cfg.widgets.kind.status' };
  const label = (w) => {
    if (w.kind === 'weather' && w.place?.name) return $t('cfg.widgets.weatherAt').replace('{place}', w.place.name);
    const title = (w.title || '').trim();
    if (title && title.toLowerCase() !== 'vertice') return title;
    return KIND_KEYS[w.kind] ? $t(KIND_KEYS[w.kind]) : title || w.kind;
  };
  const icon = (w) => (w.kind === 'weather' ? CloudSun : w.kind === 'notes' ? StickyNote : Container);

  async function run(action) {
    busy = true;
    try {
      await action();
      await widgets.refresh();
    } catch (e) {
      onError(e.message);
    } finally {
      busy = false;
    }
  }

  function move(index, step) {
    const ids = list.map((w) => w.id);
    [ids[index], ids[index + step]] = [ids[index + step], ids[index]];
    return run(() => apiPost('/api/widgets/order', { ids }, 'PUT'));
  }

  // Remover uma nota com texto apaga o texto: essa confirmação fica no WidgetsDialog.
  function remove(w) {
    return run(() => apiPost(`/api/widgets/${w.id}`, {}, 'DELETE'));
  }
</script>

<section class="card vl-glass" aria-labelledby="widgets-title">
  <div class="head">
    <div>
      <h2 id="widgets-title">{$t('widgets.title')}</h2>
      <p>{$t('widgets.help')} {$t('cfg.widgets.helpExtra')}</p>
    </div>
    <button type="button" class="vl-btn vl-btn-primary" disabled={busy || full} on:click={() => widgetsDialog.set({})}>
      <Plus size={15} /> {$t('common.add')}
    </button>
  </div>

  {#if full}<p class="hint">{$t('cfg.widgets.limit').replace('{count}', list.length)}</p>{/if}

  <ul>
    {#each list as w, i (w.id)}
      <li>
        <svelte:component this={icon(w)} size={16} />
        <span>{label(w)}</span>
        <button type="button" class="vl-icon-btn" aria-label={$t('cfg.widgets.moveUp').replace('{name}', label(w))} disabled={busy || i === 0} on:click={() => move(i, -1)}><ArrowUp size={16} /></button>
        <button type="button" class="vl-icon-btn" aria-label={$t('cfg.widgets.moveDown').replace('{name}', label(w))} disabled={busy || i === list.length - 1} on:click={() => move(i, 1)}><ArrowDown size={16} /></button>
        <button type="button" class="vl-icon-btn" aria-label={$t('cfg.widgets.remove').replace('{name}', label(w))} disabled={busy} on:click={() => remove(w)}><Trash2 size={16} /></button>
      </li>
    {:else}
      <li class="empty">{$t('widgets.none')}</li>
    {/each}
  </ul>
</section>

<style>
  .card { display: flex; flex-direction: column; gap: 14px; padding: 18px; border-radius: 10px; }
  .head { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
  h2 { margin: 0 0 4px; font-size: 16px; font-weight: 600; }
  p { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
  .hint { color: var(--vl-text-muted); }
  ul { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 6px; }
  li { display: flex; align-items: center; gap: 8px; padding: 8px 10px; border-radius: 10px; background: var(--vl-inset); font-size: 14px; }
  li span { flex: 1; min-width: 0; overflow-wrap: anywhere; }
  li.empty { justify-content: center; color: var(--vl-text-muted); background: none; }
  :global(.mobile-shell) .vl-icon-btn, :global(.mobile-shell) .vl-btn { min-height: 44px; min-width: 44px; }
</style>
