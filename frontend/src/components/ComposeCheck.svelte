<script>
  // Resultado da conferência do docker-compose.yml: o que impede, o que merece atenção e o estado das imagens.
  export let check;
  export let onLine = () => {};
  import { t } from '../lib/i18n.js';

  const unknown = (check) => check.images.filter((i) => i.state === 'unknown');
  const missing = (check) => check.images.filter((i) => i.state === 'missing');
  $: clean = !check.errors.length && !check.warnings.length && check.images.length && check.images.every((i) => i.state === 'ok');
</script>

{#if check.errors.length}
  <div class="cc cc-err" role="alert">
    <strong>{$t('st.compose.errors')}</strong>
    <ul>
      {#each check.errors as e}
        <li>{e.message} {#if e.line}<button class="vl-btn vl-btn-sm" type="button" on:click={() => onLine(e.line)}>{$t('st.compose.goLine').replace('{line}', e.line)}</button>{/if}</li>
      {/each}
    </ul>
  </div>
{/if}
{#if missing(check).length}
  <div class="cc cc-err" role="alert">
    <strong>{$t('st.compose.imageMissing')}</strong>
    <ul>{#each missing(check) as i}<li><code>{i.image}</code>: {i.detail}{$t('st.compose.checkNameSuffix')}</li>{/each}</ul>
  </div>
{/if}
{#if check.warnings.length || unknown(check).length}
  <div class="cc cc-warn">
    <strong>{$t('st.compose.checkBefore')}</strong>
    <ul>
      {#each check.warnings as w}<li>{w.message}</li>{/each}
      {#each unknown(check) as i}<li>{$t('st.compose.unknownBefore')}<code>{i.image}</code>{$t('st.compose.unknownAfter').replace('{detail}', i.detail)}</li>{/each}
    </ul>
  </div>
{/if}
{#if clean}<p class="cc cc-ok" role="status">{$t(check.images.length === 1 ? 'st.compose.validOne' : 'st.compose.validMany')}</p>{/if}

<style>
  .cc { margin: 0; padding: 10px 12px; border-radius: 10px; font-size: 13px; overflow-wrap: anywhere; }
  ul { margin: 6px 0 0; padding-left: 18px; }
  .cc-err { background: linear-gradient(var(--vl-red-soft), var(--vl-red-soft)), var(--vl-surface); border: 1px solid var(--vl-red); }
  .cc-warn { background: linear-gradient(var(--vl-amber-soft), var(--vl-amber-soft)), var(--vl-surface); border: 1px solid var(--vl-amber); }
  .cc-ok { background: linear-gradient(var(--vl-green-soft), var(--vl-green-soft)), var(--vl-surface); border: 1px solid var(--vl-green); }
</style>
