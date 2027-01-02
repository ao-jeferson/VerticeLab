<script>
  // Mais: as telas que não ficam na barra principal. Arquivos, Histórico, Aparência e Configurações.
  import { ChevronRight, UserCircle } from 'lucide-svelte';
  import { moreFor } from '../nav.js';
  import { activeRoute, settingsSection } from '../store.js';
  import { me } from '../../lib/live.js';
  import { t } from '../../lib/i18n.js';

  $: items = moreFor($me.data?.role);

  function openAccount() {
    settingsSection.set('geral');
    activeRoute.set('configuracoes');
  }
</script>

<section class="page">
  <div class="page-header"><div><h1>{$t('nav.more')}</h1></div></div>

  <div class="more-grid">
    <button type="button" class="more-card vl-glass" on:click={openAccount}>
      <UserCircle size={22} />
      <span class="more-text"><strong>{$me.data?.username ?? '—'}</strong><small>{$me.data?.role === 'admin' ? $t('role.admin') : $t('role.user')} · {$t('rc.moreAccount')}</small></span>
      <ChevronRight size={16} />
    </button>
    {#each items as item (item.id)}
      <button type="button" class="more-card vl-glass" on:click={() => activeRoute.set(item.id)}>
        <svelte:component this={item.icon} size={20} />
        <span class="more-text"><strong>{$t(item.labelKey)}</strong></span>
        <ChevronRight size={16} />
      </button>
    {/each}
  </div>
</section>

<style>
  .more-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 260px), 1fr)); gap: 12px; }
  .more-card { display: flex; align-items: center; gap: 14px; min-height: 64px; padding: 14px 16px; border: 1px solid var(--vl-border); border-radius: 10px; color: var(--vl-text); font: inherit; text-align: left; cursor: pointer; }
  .more-text { flex: 1; min-width: 0; display: flex; flex-direction: column; }
  .more-text small { font-size: 13px; color: var(--vl-text-muted); }
</style>
