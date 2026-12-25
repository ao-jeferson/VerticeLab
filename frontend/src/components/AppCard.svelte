<script>
  import HealthBadge from './HealthBadge.svelte';
  export let app;
  $: hue = [...(app.name || '?')].reduce((a, c) => a + c.charCodeAt(0), 0) % 360;
  $: pretty = (app.name || '?').replace(/_migrated/g, '').replace(/[-_]+/g, ' ').trim();
  $: host = app.url ? app.url.replace(/^https?:\/\//, '').replace(/\/$/, '') : '';
</script>
<article class="card">
  <div class="top">
    <div class="icon" aria-hidden="true" style={`color:hsl(${hue} 60% 62%)`}>{(pretty || '?').charAt(0).toUpperCase()}</div>
    <HealthBadge state={app.status || 'unknown'} />
  </div>
  <h3 title={app.name}><a class="name" href={`#/app/${encodeURIComponent(app.name)}`}>{pretty}</a></h3>
  <p class="sub">{app.project ? `Projeto ${app.project.replace(/_migrated/g, '')}` : app.category || 'Aplicativo'}</p>
  {#if host}
    <a class="route" href={app.url} target="_blank" rel="noreferrer" title={app.url}>◉ {host} <span aria-hidden="true">↗</span></a>
  {:else}
    <span class="route none">Sem rota pública</span>
  {/if}
  <div class="foot"><a class="detail" href={`#/app/${encodeURIComponent(app.name)}`}>Detalhes →</a></div>
</article>
<style>
  .card{display:flex;flex-direction:column;gap:.45rem;padding:1rem 1.05rem;border:1px solid color-mix(in srgb,var(--vl-border) 60%,transparent);border-radius:var(--vl-radius-card);background:color-mix(in srgb,var(--vl-surface) calc(var(--vl-panel-opacity)*100%),transparent);min-width:0}
  .top{display:flex;justify-content:space-between;align-items:flex-start;gap:.6rem}
  .icon{width:52px;height:52px;flex:0 0 52px;border-radius:14px;display:grid;place-items:center;font-weight:700;font-size:1.3rem;background:var(--vl-surface-muted)}
  h3{margin:.15rem 0 0;font-size:1.08rem;text-transform:capitalize;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .sub{margin:0;color:var(--vl-text-muted);font-size:.86rem;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .route{display:block;max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:.82rem;color:var(--vl-text);text-decoration:none;background:var(--vl-surface-muted);border:1px solid var(--vl-border);border-radius:999px;padding:.32rem .7rem;margin-top:.25rem}
  .route:hover{border-color:var(--vl-accent);color:var(--vl-accent-text)}
  .route.none{color:var(--vl-text-muted)}
  .foot{margin-top:auto;padding-top:.55rem;display:flex;justify-content:flex-end}
  .name{color:inherit;text-decoration:none}
  .detail{font-weight:600;font-size:.84rem;text-decoration:none;color:var(--vl-text-muted);padding:.2rem 0}
  .detail:hover{border-color:var(--vl-accent);color:var(--vl-accent-text)}
  @media(max-width:760px){.card{padding:.85rem}.icon{width:46px;height:46px;flex-basis:46px;border-radius:13px;font-size:1.2rem}h3{font-size:.98rem}}
</style>
