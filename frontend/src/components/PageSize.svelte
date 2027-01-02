<script>
  // Quantos itens mostrar, igual em toda lista paginada. `list` identifica onde a escolha fica guardada.
  import { PAGE_SIZES, savePageSize } from '../lib/page-size.js';
  import { t } from '../lib/i18n.js';

  export let list;
  export let value;
  export let onChange = () => {};
</script>

<label>{$t('st.pageSize.show')}
  <select class="vl-select" bind:value on:change={() => { savePageSize(list, value); onChange(); }}>
    {#each PAGE_SIZES as size}<option value={size}>{size || $t('st.pageSize.all')}</option>{/each}
  </select>
</label>

<style>
  label { display: inline-flex; align-items: center; gap: 8px; font-size: 13px; color: var(--vl-text-muted); white-space: nowrap; }
  select { width: auto; }
</style>
