<script>
  import { Globe } from 'lucide-svelte';
  import { apiPost } from '../../../lib/api.js';
  import { t, locale, setLocale, LANGUAGES } from '../../../lib/i18n.js';
  export let languages = LANGUAGES;
  export let onError = () => {};
  export let onInfo = () => {};

  async function changeLanguage(code) {
    try {
      await apiPost('/api/auth/language', { language: code });
      setLocale(code);
      onInfo({ en: 'Language updated.', 'pt-BR': 'Idioma atualizado.', es: 'Idioma actualizado.' }[code] ?? '');
    } catch (e) { onError(e.message); }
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

<style>
  .panel { padding: 18px; border-radius: var(--vl-radius-lg); display: flex; flex-direction: column; gap: 12px; }
  .panel-head h3 { margin: 0; display: flex; align-items: center; gap: 8px; font-size: 15px; }
  .muted { margin: 0; font-size: 13px; color: var(--vl-text-muted); display: flex; gap: 6px; align-items: center; }
</style>
