<script>
  // Um grupo do Início: o nome e os containers ou serviços que estão dentro dele.
  import StatusWidget from './StatusWidget.svelte';
  export let widget;
  export let members = [];
</script>

<section class="group vl-glass">
  <h3>{widget.title}</h3>
  {#if members.length}
    <div class="items">
      {#each members as item (item.id)}
        <StatusWidget widget={item} />
      {/each}
    </div>
  {:else}
    <p>Nenhum container ou serviço neste grupo ainda. Coloque um pelo botão Organizar.</p>
  {/if}
</section>

<style>
  .group { grid-column: 1 / -1; display: flex; flex-direction: column; gap: 10px; min-width: 0; padding: 16px; border-radius: 14px; }
  h3 { margin: 0; font-size: 15px; font-weight: 600; overflow-wrap: anywhere; }
  p { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
  .items { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(240px, 100%), 1fr)); gap: 10px; }
</style>
