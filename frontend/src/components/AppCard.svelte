
<script>import HealthBadge from './HealthBadge.svelte'; export let app;</script>
<article class="card">
  <div class="icon" aria-hidden="true">{(app.name||'?').charAt(0).toUpperCase()}</div>
  <div class="body">
    <h3>{app.name}</h3>
    <p>{app.stack ? `Stack ${app.stack}` : app.category || 'Aplicativo'}</p>
    {#if app.url}<a href={app.url} target="_blank" rel="noreferrer">{app.url.replace('https://','')}</a>{/if}
  </div>
  <HealthBadge state={app.status||'unknown'} />
  <a class="detail" href={`#/app/${encodeURIComponent(app.name)}`}>Detalhes</a>
</article>
<style>
.card{display:flex;gap:.8rem;align-items:flex-start;padding:1rem;border:1px solid var(--vl-border);border-radius:var(--vl-radius-card);background:color-mix(in srgb,var(--vl-surface) calc(var(--vl-panel-opacity)*100%),transparent);backdrop-filter:blur(var(--vl-wallpaper-blur))}
.icon{width:44px;height:44px;flex:0 0 44px;border-radius:12px;display:grid;place-items:center;font-weight:800;color:var(--vl-accent);background:var(--vl-surface-muted);border:1px solid var(--vl-border)}
.body{flex:1;min-width:0}h3{margin:0;font-size:1rem;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}p{margin:.2rem 0;color:var(--vl-text-muted);font-size:.85rem}a{color:var(--vl-accent);font-size:.82rem;word-break:break-all}.detail{white-space:nowrap}
</style>
