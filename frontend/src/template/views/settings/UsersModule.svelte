<script>
  import { Users, Plus, Trash2 } from 'lucide-svelte';
  import { apiPost } from '../../../lib/api.js';
  import { t } from '../../../lib/i18n.js';
  import Loading from '../../../components/Loading.svelte';
  export let users = [];
  export let me = null;
  export let onChange = () => {};
  export let onError = () => {};

  const ROLE_LABEL = { admin: 'Administrador', user: 'Usuário' };
  let newUser = '', newPass = '', newRole = 'user', busy = '';

  async function addUser() {
    busy = 'add';
    try {
      const list = await apiPost('/api/users', { username: newUser.trim(), password: newPass, role: newRole });
      newUser = ''; newPass = ''; newRole = 'user';
      onChange(list);
    } catch (e) { onError(e.message); }
    finally { busy = ''; }
  }

  async function removeUser(name) {
    busy = `rm:${name}`;
    try {
      const r = await fetch(`/api/users/${encodeURIComponent(name)}`, { method: 'DELETE', credentials: 'same-origin' });
      const body = await r.json();
      if (!r.ok) throw new Error(body.detail || `HTTP ${r.status}`);
      onChange(body);
    } catch (e) { onError(e.message); }
    finally { busy = ''; }
  }
</script>

<div class="panel vl-glass">
  <div class="panel-head"><h3><Users size={16} /> {$t('settings.users')}</h3></div>
  <div class="user-list">
    {#each users as u}
      <div class="user-row">
        <div>
          <strong>{u.username}</strong>
          <span class="muted"> · {$t('settings.users.role')}: {ROLE_LABEL[u.role] ?? u.role}</span>
        </div>
        {#if me && me.username !== u.username}
          <button class="vl-btn vl-btn-ghost vl-btn-sm" disabled={!!busy} on:click={() => removeUser(u.username)}>
            {#if busy === `rm:${u.username}`}<Loading inline />{:else}<Trash2 size={14} />{/if} {$t('settings.users.remove')}
          </button>
        {/if}
      </div>
    {/each}
  </div>
  <form class="user-form" on:submit|preventDefault={addUser}>
    <input class="vl-input" placeholder="Nome de usuário" bind:value={newUser} required />
    <input class="vl-input" type="password" placeholder="Senha (mínimo 3 caracteres)" bind:value={newPass} autocomplete="new-password" required />
    <select class="vl-input" bind:value={newRole}>
      <option value="user">Usuário</option>
      <option value="admin">Administrador</option>
    </select>
    <button class="vl-btn vl-btn-primary" type="submit" disabled={!!busy}>{#if busy === 'add'}<Loading inline />{:else}<Plus size={14} />{/if} {$t('settings.users.add')}</button>
  </form>
</div>

<style>
  .panel { padding: 18px; border-radius: var(--vl-radius-lg); display: flex; flex-direction: column; gap: 12px; }
  .panel-head h3 { margin: 0; display: flex; align-items: center; gap: 8px; font-size: 15px; }
  .muted { font-size: 13px; color: var(--vl-text-muted); }
  .user-list { display: flex; flex-direction: column; gap: 8px; }
  .user-row { display: flex; align-items: center; justify-content: space-between; gap: 8px; font-size: 13.5px; }
  .user-form { display: grid; grid-template-columns: 1fr 1fr 130px auto; gap: 8px; }
  @media (max-width: 900px) { .user-form { grid-template-columns: 1fr; } }
  /* No celular e na prévia do celular, onde a largura da janela não serve de medida. */
  :global(.mobile-shell) .user-form { grid-template-columns: minmax(0, 1fr); }
  :global(.mobile-shell) .user-row > div { min-width: 0; overflow-wrap: anywhere; }
</style>
