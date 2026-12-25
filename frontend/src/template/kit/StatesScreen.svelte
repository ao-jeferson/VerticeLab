<script>
  // Tela genérica de estados: toda tela que consulta a API precisa dos quatro.
  import Loading from '../../components/Loading.svelte';
  const states = ['Carregando', 'Vazio', 'Erro', 'Pronto'];
  let state = states[0];
</script>

<div class="screen">
  <div class="vl-tabs" role="tablist">
    {#each states as s}<button role="tab" aria-selected={state === s} on:click={() => (state = s)}>{s}</button>{/each}
  </div>
  {#if state === 'Carregando'}
    <Loading text="Carregando backups…" />
  {:else if state === 'Vazio'}
    <div class="vl-empty"><strong>Nenhum backup ainda</strong><p>Crie o primeiro para poder voltar atrás.</p><button class="vl-btn vl-btn-primary">Criar backup</button></div>
  {:else if state === 'Erro'}
    <div class="vl-alert vl-alert-red" role="alert"><strong>O painel não respondeu.</strong> Confira se o servidor está ligado.</div>
    <button class="vl-btn">Tentar de novo</button>
  {:else}
    <div class="vl-alert vl-alert-green"><strong>Backup criado.</strong> O arquivo está no volume de dados do painel.</div>
  {/if}
</div>

<style>
  .screen { display: flex; flex-direction: column; gap: 14px; align-items: flex-start; }
  .screen > :global(*) { max-width: 100%; }
  .screen > .vl-empty { align-self: stretch; }
</style>
