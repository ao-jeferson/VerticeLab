<script>
  // Instalação não concluída e estado ilegível: explica o problema em vez de cair no login.
  import VersionTag from './VersionTag.svelte';
  import { t } from '../lib/i18n.js';
  export let status = null;
  export let onRetry = () => {};
</script>

<section class="problem vl-glass" role="alert">
  <h1>{$t('su.problemTitle')}</h1>
  {#if !status}
    <p>{$t('su.noAnswer')}</p>
  {:else if status.db_error === 'password'}
    <p>{$t('su.dbPassword').split('{file}')[0]}<code>infra/.env</code>{$t('su.dbPassword').split('{file}')[1]}</p>
    <p>{$t('su.dbPasswordFix').split('{cmd}')[0]}<code>sudo bash install.sh</code>{$t('su.dbPasswordFix').split('{cmd}')[1]}</p>
  {:else}
    <p>{$t('su.dbDown').split('{ps}')[0]}<code>docker ps</code>{$t('su.dbDown').split('{ps}')[1].split('{logs}')[0]}<code>docker logs verticelab-postgres</code>{$t('su.dbDown').split('{logs}')[1]}</p>
  {/if}
  <button class="vl-btn vl-btn-primary" type="button" on:click={onRetry}>{$t('common.retry')}</button>
  <VersionTag />
</section>

<style>
  .problem { width: min(560px, 92vw); margin: 8vh auto; padding: 28px; border-radius: var(--vl-radius-lg); display: flex; flex-direction: column; gap: 12px; color: var(--vl-text); }
  h1 { margin: 0; font-size: 20px; }
  p { margin: 0; font-size: 14px; color: var(--vl-text-muted); }
  code { color: var(--vl-text); overflow-wrap: anywhere; }
</style>
