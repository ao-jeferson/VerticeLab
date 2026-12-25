<script>
  // Tela genérica de detalhe: cabeçalho com estado, abas e indicadores. Os valores são de exemplo.
  export let item = { name: 'jellyfin', url: 'jellyfin.exemplo.com', status: 'Ativo' };
  export let stats = [
    { label: 'Processador', value: '12%', note: '4 núcleos', percent: 12 },
    { label: 'Memória', value: '1,8 GB', note: 'de 4 GB', percent: 45 },
    { label: 'Disco', value: '88%', note: '440 de 500 GB', percent: 88 },
  ];
  const tabs = ['Visão geral', 'Logs', 'Versões'];
  let tab = tabs[0];
</script>

<div class="screen">
  <header>
    <div>
      <h2>{item.name}</h2>
      <p>{item.url}</p>
    </div>
    <span class="vl-badge vl-badge-green"><span class="vl-dot vl-dot-green"></span> {item.status}</span>
  </header>
  <div class="vl-tabs" role="tablist">
    {#each tabs as t}<button role="tab" aria-selected={tab === t} on:click={() => (tab = t)}>{t}</button>{/each}
  </div>
  {#if tab === tabs[0]}
    <div class="stats">
      {#each stats as s}
        <div class="vl-stat">
          <span>{s.label}</span><strong>{s.value}</strong><small>{s.note}</small>
          <div class="vl-progress" class:warn={s.percent > 85} role="progressbar" aria-label={s.label} aria-valuenow={s.percent} aria-valuemin="0" aria-valuemax="100"><i style="width: {s.percent}%"></i></div>
        </div>
      {/each}
    </div>
  {:else}
    <div class="vl-empty"><strong>{tab}</strong><p>Coloque aqui o conteúdo desta aba.</p></div>
  {/if}
</div>

<style>
  .screen { display: flex; flex-direction: column; gap: 14px; }
  header { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; }
  h2, p { margin: 0; }
  h2 { font-size: 18px; }
  header p { font-size: 13px; color: var(--vl-text-muted); }
  .stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; }
</style>
