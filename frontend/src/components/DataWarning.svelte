<script>
  // App em uso com dados só dentro do container. O painel avisa e mostra os passos; não move nem apaga nada.
  export let name;
  export let warning; // { folders, commands }
  import { t } from '../lib/i18n.js';
</script>

<div class="data-warning" role="alert">
  <strong>{$t('st.dataWarn.title').replace('{name}', name)}</strong>
  <p>{$t(warning.folders.length > 1 ? 'st.dataWarn.foldersMany' : 'st.dataWarn.foldersOne').replace('{folders}', warning.folders.join(', '))}</p>
  <p>{$t('st.dataWarn.keep')}</p>
  <pre>{warning.commands.join('\n')}</pre>
  <p>{$t('st.dataWarn.stoppedBefore')}<code>sudo docker start {name}</code>{$t('st.dataWarn.stoppedAfter')}</p>
</div>

<style>
  .data-warning {
    display: flex; flex-direction: column; gap: 8px; padding: 12px 14px; border-radius: 10px; min-width: 0;
    font-size: 13px; background: var(--vl-amber-soft); border: 1px solid var(--vl-amber); overflow-wrap: anywhere;
  }
  p { margin: 0; }
  pre { margin: 0; padding: 10px; border-radius: 8px; overflow-x: auto; font-size: 12px; background: rgba(0, 0, 0, 0.16); border: 1px solid var(--vl-border); }
</style>
