<script>
  import { onMount } from 'svelte';
  import { api } from '../../lib/api.js';
  import { t, LANGUAGES } from '../../lib/i18n.js';
  import ConfigModule from './settings/ConfigModule.svelte';
  import SessionModule from './settings/SessionModule.svelte';
  import UsersModule from './settings/UsersModule.svelte';
  import ServicesModule from './settings/ServicesModule.svelte';
  import NotificationsModule from './settings/NotificationsModule.svelte';
  import EnvModule from './settings/EnvModule.svelte';

  let users = [];
  let languages = LANGUAGES;
  let me = null;
  let err = '';
  let info = '';

  async function load() {
    try {
      const data = await api('/api/users');
      users = data.users;
      languages = data.languages;
      me = await api('/api/auth/me');
    } catch (e) {
      err = e.message;
    }
  }

  onMount(load);
</script>

<section class="page">
  <div class="page-header">
    <div>
      <h1>{$t('settings.title')}</h1>
      <p>{$t('settings.subtitle')}</p>
    </div>
  </div>

  {#if err}<p class="settings-error" role="alert">{err}</p>{/if}
  {#if info}<p class="settings-info" role="status">{info}</p>{/if}

  <div class="settings-grid">
    <ConfigModule {languages} onError={(m) => (err = m)} onInfo={(m) => (info = m)} />
    <SessionModule {me} onError={(m) => (err = m)} />
    <UsersModule {users} {me} onChange={(list) => (users = list)} onError={(m) => (err = m)} />
    <ServicesModule />
    <NotificationsModule onError={(m) => (err = m)} onInfo={(m) => (info = m)} />
    <EnvModule onError={(m) => (err = m)} onInfo={(m) => (info = m)} />
  </div>
</section>

<style>
  .page { display: flex; flex-direction: column; gap: 16px; }
  .page-header h1 { margin: 0; font-size: 24px; font-weight: 700; }
  .page-header p { margin: 4px 0 0; font-size: 13px; color: var(--vl-text-muted); }
  .settings-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
  .settings-error { color: var(--vl-red); margin: 0; font-size: 13px; }
  .settings-info { color: var(--vl-green); margin: 0; font-size: 13px; }
  @media (max-width: 900px) { .settings-grid { grid-template-columns: 1fr; } }
</style>
