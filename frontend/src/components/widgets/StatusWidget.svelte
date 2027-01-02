<script>
  // Estado de um container ou serviço.
  import { containers, routes } from '../../lib/live.js';
  import { statusLabel } from '../../lib/apps.js';
  import { t } from '../../lib/i18n.js';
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
  <div class="muted">{container ? $t('hm.w.status.container') : $t('hm.w.status.service')}</div>
  <div class="muted">
    <span class="vl-dot {ok ? 'vl-dot-green' : 'vl-dot-red'}"></span>
    {!item ? (source.loading ? $t('hm.w.status.reading') : $t('hm.w.status.notFound')) : container ? statusLabel(item.status, $t) : ok ? $t('hm.w.status.online') : $t('hm.w.status.unavailable')}
  </div>
</section>

<style>
  .widget { display: flex; flex-direction: column; gap: 8px; min-width: 0; padding: 16px; border-radius: 10px; }
  .name { font-size: 15px; font-weight: 600; overflow-wrap: anywhere; }
  .muted { display: flex; align-items: center; gap: 6px; margin: 0; font-size: 13px; color: var(--vl-text-muted); }
</style>
