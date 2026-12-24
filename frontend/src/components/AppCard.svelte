<script>
  import HealthBadge from './HealthBadge.svelte';
  export let app;
  $: hue = [...(app.name || '?')].reduce((a, c) => a + c.charCodeAt(0), 0) % 360;
  $: pretty = (app.name || '?').replace(/_migrated/g, '').replace(/[-_]+/g, ' ').trim();
  $: host = app.url ? app.url.replace(/^https?:\/\//, '').replace(/\/$/, '') : '';
</script>
<article class="card">
  <div class="top">
    <div class="icon" aria-hidden="true" style={`background:linear-gradient(140deg,hsl(${hue} 65% 45%),hsl(${(hue + 45) % 360} 70% 32%))`}>{(pretty || '?').charAt(0).toUpperCase()}</div>
    <HealthBadge state={app.status || 'unknown'} />
  </div>
  <h3 title={app.name}>{pretty}</h3>
  <p class="sub">{app.stack ? `Stack ${app.stack.replace(/_migrated/g, '')}` : app.category || 'Aplicativo'}</p>
  {#if host}
    <a class="route" href={app.url} target="_blank" rel="noreferrer" title={app.url}>◉ {host} <span aria-hidden="true">↗</span></a>
  {:else}
    <span class="route none">Sem rota pública</span>
  {/if}
  <div class="foot"><a class="detail" href={`#/app/${encodeURIComponent(app.name)}`}>Detalhes</a></div>
</article>
<style>
  .card{display:flex;flex-direction:column;gap:.45rem;padding:1.05rem 1.1rem;border:1px solid var(--vl-border);border-radius:var(--vl-radius-card);background:color-mix(in srgb,var(--vl-surface) calc(var(--vl-panel-opacity)*100%),transparent);backdrop-filter:blur(var(--vl-wallpaper-blur,18px)) saturate(1.15);box-shadow:0 10px 26px rgb(0 0 0/.14);min-width:0}
  .top{display:flex;justify-content:space-between;align-items:flex-start;gap:.6rem}
  .icon{width:56px;height:56px;flex:0 0 56px;border-radius:16px;display:grid;place-items:center;font-weight:800;font-size:1.45rem;color:#fff;box-shadow:inset 0 1px 0 rgb(255 255 255/.35),0 8px 18px rgb(0 0 0/.25)}
  h3{margin:.15rem 0 0;font-size:1.08rem;text-transform:capitalize;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .sub{margin:0;color:var(--vl-text-muted);font-size:.86rem;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .route{display:block;max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:.82rem;color:var(--vl-text);text-decoration:none;background:var(--vl-surface-muted);border:1px solid var(--vl-border);border-radius:999px;padding:.32rem .7rem;margin-top:.25rem}
  .route:hover{border-color:var(--vl-accent);color:var(--vl-accent)}
  .route.none{color:var(--vl-text-muted)}
  .foot{margin-top:auto;padding-top:.55rem;display:flex;justify-content:flex-end}
  .detail{font-weight:700;font-size:.86rem;text-decoration:none;padding:.35rem .8rem;border:1px solid var(--vl-border);border-radius:999px;color:var(--vl-text)}
  .detail:hover{border-color:var(--vl-accent);color:var(--vl-accent)}
  @media(max-width:760px){.card{padding:.85rem}.icon{width:46px;height:46px;flex-basis:46px;border-radius:13px;font-size:1.2rem}h3{font-size:.98rem}}
</style>
