<script>
  // Banner de alertas ativos do layout operacional. Aparece por 10 segundos e
  // some sozinho; o mesmo assunto já visto não volta — só assunto novo,
  // severidade maior ou contagem materialmente maior faz reaparecer.
  // "Ignorar tudo" esconde na hora. O alerta continua aberto em Operação, nas
  // notificações e no contador do sino: só o banner sai da frente.
  import { onDestroy, onMount } from 'svelte';
  import { AlertTriangle, X } from 'lucide-svelte';
  import { alerts, installedApps, isAdmin } from '../../lib/live.js';
  import {
    ALERT_BANNER_MS, alertBannerSignature, groupAlerts, hasNewBannerAlerts, pruneBannerSignature,
  } from '../../lib/alerts.js';
  import { activeRoute, hostDetail, openAppPanel, settingsSection } from '../store.js';
  import { t, locale } from '../../lib/i18n.js';

  const SEEN_KEY = 'verticelab.alertBannerSeen.v1';
  let seen = {};
  try { seen = JSON.parse(localStorage.getItem(SEEN_KEY) || '{}') || {}; } catch { seen = {}; }

  let visible = false;
  let remaining = ALERT_BANNER_MS;
  let paused = false;
  let shownSignature = '';
  let timer;

  $: grouped = groupAlerts($alerts.data?.alerts ?? []);
  $: signature = JSON.stringify(alertBannerSignature(grouped));

  function persistSeen() {
    try { localStorage.setItem(SEEN_KEY, JSON.stringify(seen)); } catch { /* sem storage, vale a sessão */ }
  }

  function markSeen() {
    seen = { ...pruneBannerSignature(seen, grouped), ...alertBannerSignature(grouped) };
    persistSeen();
  }

  function hide() {
    visible = false;
    markSeen();
  }

  // Assunto que sumiu sai do visto (se voltar, é episódio novo e avisa).
  // Assunto novo/pior com banner escondido: mostra e reinicia os 10 s.
  $: if (signature !== shownSignature) {
    const pruned = pruneBannerSignature(seen, grouped);
    if (JSON.stringify(pruned) !== JSON.stringify(seen)) { seen = pruned; persistSeen(); }
    if (grouped.length > 0 && hasNewBannerAlerts(seen, grouped)) {
      visible = true;
      remaining = ALERT_BANNER_MS;
      shownSignature = signature;
    } else if (grouped.length === 0) {
      visible = false;
      shownSignature = signature;
    }
  }

  onMount(() => {
    const TICK = 250;
    timer = setInterval(() => {
      if (!visible || paused || document.hidden) return;
      remaining -= TICK;
      if (remaining <= 0) hide();
    }, TICK);
  });
  onDestroy(() => clearInterval(timer));

  function openAlert(a) {
    const app = ($installedApps.data ?? []).find((item) => item.key === a.app || item.id === a.app || item.name === a.app);
    if (a.kind === 'backup' && $isAdmin) {
      settingsSection.set('backup');
      activeRoute.set('configuracoes');
    } else if (a.kind === 'disk' || a.kind === 'smart') {
      activeRoute.set('operacao');
      hostDetail.set('storage');
    } else if (a.kind === 'temp') {
      activeRoute.set('operacao');
      hostDetail.set('sensors');
    } else if (app) {
      openAppPanel(app, 'logs');
    } else {
      activeRoute.set('operacao');
    }
  }

  const when = (a) => {
    const at = a.latest || a.since || a.started;
    if (!at) return '';
    const date = new Date(at);
    return Number.isNaN(date.getTime()) ? '' : date.toLocaleString($locale, {
      day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit',
    });
  };
</script>

{#if visible}
  <section
    class="alert-banner"
    aria-label={$t('alert.activeAria')}
    on:mouseenter={() => { paused = true; }}
    on:mouseleave={() => { paused = false; }}
    on:focusin={() => { paused = true; }}
    on:focusout={() => { paused = false; }}
    on:touchstart={() => { paused = true; }}
    on:touchend={() => { paused = false; }}
  >
    <div class="alert-summary">
      <AlertTriangle size={18} />
      <div>
        <strong>{grouped.length === 1 ? $t('alert.oneNeedsAction') : $t('alert.manyNeedsAction').replace('{count}', grouped.length)}</strong>
        <span>{$t('alert.onlyAttention')}</span>
        <span>{$t('alert.healthyNoBanner')}</span>
      </div>
    </div>

    <div class="alert-cards">
      {#each grouped.slice(0, 2) as a (a.subject)}
        <article class="alert-card">
          <span class="alert-dot" aria-hidden="true"></span>
          <div class="alert-text">
            <strong>{a.text}{#if a.count > 1} <span class="count">×{a.count}</span>{/if}</strong>
            {#if when(a)}<span>{when(a)}{a.app ? ` · ${a.app}` : ''}</span>{/if}
          </div>
          <button type="button" on:click={() => openAlert(a)}>{$t('alert.seeDetails')}</button>
        </article>
      {/each}
      {#if grouped.length > 2}
        <button type="button" class="more-alerts" on:click={() => activeRoute.set('operacao')}>
          +{grouped.length - 2} {$t('alert.moreInOps')}
        </button>
      {/if}
    </div>

    <button type="button" class="dismiss" on:click={hide}>
      {$t('alert.ignoreAll')} <X size={15} />
    </button>
  </section>
{/if}

<style>
  .alert-banner {
    display: flex;
    align-items: stretch;
    gap: 18px;
    margin: 10px 14px 0;
    padding: 12px 16px;
    border: 1px solid rgba(239, 68, 68, .45);
    border-left: 3px solid var(--vl-red);
    border-radius: 8px;
    background: linear-gradient(90deg, rgba(239, 68, 68, .14), rgba(239, 68, 68, .05)), var(--vl-surface-solid);
    color: var(--vl-text);
  }
  .alert-summary { display: flex; gap: 10px; align-items: flex-start; min-width: 230px; color: var(--vl-red); }
  .alert-summary strong { display: block; color: var(--vl-text); font-size: 13px; margin-bottom: 3px; }
  .alert-summary span { display: block; color: var(--vl-text-muted); font-size: 11px; line-height: 1.45; }
  .alert-cards { flex: 1; min-width: 0; display: flex; align-items: stretch; gap: 12px; }
  .alert-card {
    flex: 1; min-width: 0; display: flex; align-items: center; gap: 10px;
    padding: 8px 12px; border: 1px solid var(--vl-border); border-radius: 7px;
    background: rgba(0, 0, 0, .18);
  }
  .alert-dot { flex: none; width: 8px; height: 8px; border-radius: 50%; background: var(--vl-red); }
  .alert-text { flex: 1; min-width: 0; }
  .alert-text strong { display: block; font-size: 13px; overflow-wrap: anywhere; }
  .alert-text span { display: block; margin-top: 2px; color: var(--vl-text-muted); font-size: 11px; }
  .count { color: var(--vl-red); }
  button {
    flex: none; min-height: 34px; padding: 6px 12px; border-radius: 6px;
    border: 1px solid rgba(239, 68, 68, .45); background: rgba(239, 68, 68, .08);
    color: #fca5a5; font: inherit; font-size: 12px; font-weight: 600; cursor: pointer;
  }
  button:hover { background: rgba(239, 68, 68, .16); color: #fecaca; }
  .dismiss {
    align-self: center; display: inline-flex; align-items: center; gap: 8px;
    border-color: transparent; background: transparent; color: var(--vl-text-muted);
  }
  .dismiss:hover { background: var(--vl-surface-hover); color: var(--vl-text); }
  .more-alerts { align-self: center; }
  @media (max-width: 1100px) {
    .alert-banner { flex-wrap: wrap; }
    .alert-cards { order: 3; flex-basis: 100%; }
  }
  @media (max-width: 700px) {
    .alert-banner { margin: 8px 10px 0; padding: 11px 12px; gap: 10px; }
    .alert-summary { min-width: 0; flex: 1; }
    .alert-cards { flex-direction: column; }
    .dismiss { min-height: 44px; }
    button { min-height: 44px; }
  }
</style>
