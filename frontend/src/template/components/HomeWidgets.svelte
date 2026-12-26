<script>
  // Itens escolhidos em Configurações → Serviços para o Início.
  import { containers, routes } from '../../lib/live.js';
  import { prefs } from '../../lib/prefs.js';
</script>

{#if $prefs.widgets.length}
  <div class="widgets">
    {#each $prefs.widgets as w (w.id)}
      {@const item = w.kind === 'container'
        ? ($containers.data?.containers ?? []).find((c) => c.name === w.target)
        : ($routes.data?.routes ?? []).find((r) => r.name === w.target)}
      <div class="widget vl-glass">
        <div class="name">{w.title}</div>
        <div class="desc">{w.kind === 'container' ? 'Container' : 'Serviço'}</div>
        <div class="status">
          <span class="vl-dot {item && (item.status === 'running' || item.ok) ? 'vl-dot-green' : 'vl-dot-red'}"></span>
          <span>{!item ? 'Não encontrado' : w.kind === 'container' ? item.status : item.ok ? 'Online' : 'Indisponível'}</span>
        </div>
      </div>
    {/each}
  </div>
{/if}

<style>
  .widgets { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(150px, 100%), 1fr)); gap: 14px; }
  .widget { padding: 16px; border-radius: 14px; display: flex; flex-direction: column; gap: 8px; min-width: 0; }
  .name { font-size: 15px; font-weight: 600; overflow-wrap: anywhere; }
  .desc { font-size: 12.5px; color: var(--vl-text-muted); }
  .status { display: flex; align-items: center; gap: 6px; font-size: 12px; color: var(--vl-text-muted); }
</style>
