<script>
  // Por que o app parou e o que fazer, pelo log do container. Só para administradores.
  import { api } from '../../lib/api.js';
  import Loading from '../Loading.svelte';
  import { t } from '../../lib/i18n.js';
  export let name;

  const WHERE = { formulario: 'ap.problem.whereForm', yaml: 'ap.problem.whereYaml', recriar: 'ap.problem.whereRecreate', logs: 'ap.problem.whereLogs' };
  let state = null;
  let error = '';

  async function load() {
    try {
      state = await api(`/api/apps/${encodeURIComponent(name)}/diagnostico`);
      error = '';
    } catch (e) {
      error = e.message;
    }
  }
  load();
</script>

{#if error}
  <p class="muted" role="status">{$t('ap.problem.readError').replace('{error}', error)}</p>
{:else if !state}
  <Loading text={$t('ap.logs.reading')} />
{:else if state.problemas.length}
  <section class="problemas" aria-label={$t('ap.problem.aria')}>
    <h3>{$t('ap.problem.title')}</h3>
    {#each state.problemas as p (p.id)}
      <article>
        <strong>{p.titulo}</strong>
        <p>{p.explicacao}</p>
        <ol>
          {#each p.passos as passo}
            <li><span class="onde">{WHERE[passo.onde] ? $t(WHERE[passo.onde]) : passo.onde}:</span> {passo.texto}</li>
          {/each}
        </ol>
      </article>
    {/each}
  </section>
{/if}

<style>
  .problemas { display: flex; flex-direction: column; gap: 10px; margin-top: 22px; }
  h3 { margin: 0; font-size: 14px; }
  article { padding: 12px; border: 1px solid var(--vl-border); border-radius: 10px; display: flex; flex-direction: column; gap: 6px; }
  strong { font-size: 13px; }
  p, li { font-size: 12px; color: var(--vl-text-muted); margin: 0; }
  ol { margin: 0; padding-left: 18px; display: flex; flex-direction: column; gap: 4px; }
  .onde { color: var(--vl-text); font-weight: 600; }
  .muted { font-size: 12px; color: var(--vl-text-muted); margin-top: 22px; }
</style>
