<script>
  // Instalação não concluída e estado ilegível: explica o problema em vez de cair no login.
  import VersionTag from './VersionTag.svelte';
  export let status = null;
  export let onRetry = () => {};
</script>

<section class="problem vl-glass" role="alert">
  <h1>Não foi possível abrir o assistente</h1>
  {#if !status}
    <p>O painel não respondeu. Se ele acabou de iniciar, espere alguns segundos.</p>
  {:else if status.db_error === 'password'}
    <p>O banco de configuração recusou a senha do <code>infra/.env</code>. Isso acontece quando o arquivo é recriado e o banco de uma instalação anterior continua no servidor.</p>
    <p>Rode <code>sudo bash install.sh</code> de novo no servidor para corrigir a senha.</p>
  {:else}
    <p>O banco de configuração não respondeu. Confira no servidor com <code>docker ps</code> e <code>docker logs verticelab-postgres</code>.</p>
  {/if}
  <button class="vl-btn vl-btn-primary" type="button" on:click={onRetry}>Tentar de novo</button>
  <VersionTag />
</section>

<style>
  .problem { width: min(560px, 92vw); margin: 8vh auto; padding: 28px; border-radius: var(--vl-radius-lg); display: flex; flex-direction: column; gap: 12px; color: var(--vl-text); }
  h1 { margin: 0; font-size: 20px; }
  p { margin: 0; font-size: 14px; color: var(--vl-text-muted); }
  code { color: var(--vl-text); overflow-wrap: anywhere; }
</style>
