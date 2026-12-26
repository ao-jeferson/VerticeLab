<script>
  // Resultado da conferência do docker-compose.yml: o que impede, o que merece atenção e o estado das imagens.
  export let check;
  export let onLine = () => {};

  const unknown = (check) => check.images.filter((i) => i.state === 'unknown');
  const missing = (check) => check.images.filter((i) => i.state === 'missing');
  $: clean = !check.errors.length && !check.warnings.length && check.images.length && check.images.every((i) => i.state === 'ok');
</script>

{#if check.errors.length}
  <div class="cc cc-err" role="alert">
    <strong>O arquivo tem erros</strong>
    <ul>
      {#each check.errors as e}
        <li>{e.message} {#if e.line}<button class="vl-btn vl-btn-sm" type="button" on:click={() => onLine(e.line)}>Ir para a linha {e.line}</button>{/if}</li>
      {/each}
    </ul>
  </div>
{/if}
{#if missing(check).length}
  <div class="cc cc-err" role="alert">
    <strong>Imagem não encontrada</strong>
    <ul>{#each missing(check) as i}<li><code>{i.image}</code>: {i.detail}. Confira o nome na documentação do app.</li>{/each}</ul>
  </div>
{/if}
{#if check.warnings.length || unknown(check).length}
  <div class="cc cc-warn">
    <strong>Confira antes de publicar</strong>
    <ul>
      {#each check.warnings as w}<li>{w.message}</li>{/each}
      {#each unknown(check) as i}<li>Não foi possível conferir se a imagem <code>{i.image}</code> existe ({i.detail}).</li>{/each}
    </ul>
  </div>
{/if}
{#if clean}<p class="cc cc-ok" role="status">Arquivo válido e {check.images.length === 1 ? 'imagem encontrada' : 'imagens encontradas'}.</p>{/if}

<style>
  .cc { margin: 0; padding: 10px 12px; border-radius: 10px; font-size: 13px; overflow-wrap: anywhere; }
  ul { margin: 6px 0 0; padding-left: 18px; }
  .cc-err { background: linear-gradient(var(--vl-red-soft), var(--vl-red-soft)), var(--vl-surface); border: 1px solid var(--vl-red); }
  .cc-warn { background: linear-gradient(var(--vl-amber-soft), var(--vl-amber-soft)), var(--vl-surface); border: 1px solid var(--vl-amber); }
  .cc-ok { background: linear-gradient(var(--vl-green-soft), var(--vl-green-soft)), var(--vl-surface); border: 1px solid var(--vl-green); }
</style>
