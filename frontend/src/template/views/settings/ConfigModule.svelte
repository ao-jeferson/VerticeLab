<script>
  import { Globe, RotateCcw, AlertTriangle } from 'lucide-svelte';
  import { apiPost } from '../../../lib/api.js';
  import { t, locale, setLocale, LANGUAGES } from '../../../lib/i18n.js';
  import Loading from '../../../components/Loading.svelte';
  export let languages = LANGUAGES;
  export let onError = () => {};
  export let onInfo = () => {};

  let resetConfirm = '', resetting = false;

  async function changeLanguage(code) {
    try {
      await apiPost('/api/auth/language', { language: code });
      setLocale(code);
      onInfo(code === 'en' ? 'Language updated.' : 'Idioma atualizado.');
    } catch (e) { onError(e.message); }
  }

  async function resetAll() {
    resetting = true;
    try {
      await apiPost('/api/setup/reset', { confirm: resetConfirm });
      location.reload();
    } catch (e) { onError(e.message); resetting = false; }
  }
</script>

<div class="panel vl-glass">
  <div class="panel-head"><h3><Globe size={16} /> {$t('settings.language')}</h3></div>
  <p class="muted">{$t('settings.language.help')}</p>
  <select class="vl-input" value={$locale} on:change={(e) => changeLanguage(e.currentTarget.value)}>
    {#each Object.entries(languages) as [code, label]}
      <option value={code}>{label}</option>
    {/each}
  </select>
</div>

<div class="panel vl-glass danger-panel">
  <div class="panel-head"><h3><RotateCcw size={16} /> {$t('settings.reset')}</h3></div>
  <p class="muted"><AlertTriangle size={14} /> {$t('settings.reset.help')}</p>
  <label class="field">{$t('settings.reset.confirm')}
    <input class="vl-input" bind:value={resetConfirm} autocomplete="off" />
  </label>
  <button class="vl-btn vl-btn-danger" disabled={resetConfirm !== 'RESETAR' || resetting} on:click={resetAll}>
    {#if resetting}<Loading inline />{/if} {$t('settings.reset.button')}
  </button>
</div>

<style>
  .panel { padding: 18px; border-radius: var(--vl-radius-lg); display: flex; flex-direction: column; gap: 12px; }
  .panel-head h3 { margin: 0; display: flex; align-items: center; gap: 8px; font-size: 15px; }
  .muted { margin: 0; font-size: 13px; color: var(--vl-text-muted); display: flex; gap: 6px; align-items: center; }
  .field { display: flex; flex-direction: column; gap: 6px; font-size: 12.5px; color: var(--vl-text-muted); }
  .danger-panel { border-color: var(--vl-red-soft); }
</style>
