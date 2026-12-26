<script>
  // Estado de um container ou serviço.
  import { containers, routes } from '../../lib/live.js';
  import { statusLabel } from '../../lib/apps.js';
  export let widget;

  $: container = widget.kind === 'container';
  $: source = container ? $containers : $routes;
  $: item = container
    ? (source.data?.containers ?? []).find((c) => c.name === widget.target)
    : (source.data?.routes ?? []).find((r) => r.name === widget.target);
  $: ok = item && (item.status === 'running' || item.ok);
</script>

<section class="widget vl-glass">
  <div class="name">{widget.title}</div>
  <div class="muted">{container ? 'Container' : 'Serviço'}</div>
  <div class="muted">
    <span class="vl-dot {ok ? 'vl-dot-green' : 'vl-dot-red'}"></span>
    {!item ? (source.loading ? 'Lendo…' : 'Não encontrado') : container ? statusLabel(item.status) : ok ? 'Online' : 'Indisponível'}
  </div>
</section>

<style>
  .widget { display: flex; flex-direction: column; gap: 8px; min-width: 0; padding: 16px; border-radius: 14px; }
  .name { font-size: 15px; font-weight: 600; overflow-wrap: anywhere; }
  .muted { display: flex; align-items: center; gap: 6px; margin: 0; font-size: 12.5px; color: var(--vl-text-muted); }
</style>
