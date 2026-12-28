<script>
  // Backup de todos os apps: destino, horário, chave de recuperação e situação de cada um.
  import { DatabaseBackup, KeyRound } from 'lucide-svelte';
  import { apiPost } from '../../../lib/api.js';
  import { appBackups, installedApps } from '../../../lib/live.js';
  import { backupState, FREQUENCIES } from '../../../lib/backup.js';
  import { openAppPanel } from '../../store.js';
  import Loading from '../../../components/Loading.svelte';
  import PasswordDialog from '../../../components/PasswordDialog.svelte';

  const HOURS = Array.from({ length: 24 }, (_, h) => h);
  const zone = Intl.DateTimeFormat().resolvedOptions().timeZone;

  let form = null, busy = false, error = '', message = '';
  let asking = false, keyError = '', key = '', typedKey = '';

  $: view = $appBackups.data;
  // Só preenche uma vez: a leitura periódica não pode apagar o que a pessoa digita.
  $: if (view && !form) form = { hour: view.settings.hour, location: view.settings.location, mirror: view.settings.mirror ?? '' };
  $: scheduled = view?.apps.filter((a) => a.frequency !== 'off').length ?? 0;

  async function send(path, body, method, done) {
    busy = true; error = ''; message = '';
    try { await apiPost(path, body, method); message = done; await appBackups.refresh(); }
    catch (e) { error = e.message; }
    busy = false;
  }

  const save = () => send('/api/app-backups/settings', { ...form, timezone: zone }, 'PUT', 'Configuração de backup salva.');
  const scheduleAll = (frequency) => send('/api/app-backups/schedule', { frequency }, 'POST',
    frequency === 'off' ? 'Agenda desligada em todos os apps.' : 'Agenda ligada em todos os apps. O primeiro backup sai no próximo horário.');
  async function connect() {
    await send('/api/app-backups/connect', { key: typedKey }, 'POST', 'Backups existentes ligados a este painel.');
    if (!error) typedKey = '';
  }

  async function reveal(password) {
    busy = true; keyError = '';
    try { key = (await apiPost('/api/app-backups/recovery-key', { password })).key; asking = false; }
    catch (e) { keyError = e.message; }
    busy = false;
  }

  function open(name) {
    const app = $installedApps.data?.find((a) => a.id === name && !a.platform);
    if (app) openAppPanel(app, 'backup');
  }
</script>

<div class="panel vl-glass">
  <h3><DatabaseBackup size={16} /> Backup dos apps</h3>
  {#if !view || !form}
    {#if $appBackups.error}<p class="error" role="alert">Não foi possível ler os backups: {$appBackups.error}</p>{:else}<Loading inline text="Lendo os backups…" />{/if}
  {:else}
    <p>Cada cópia guarda só o que mudou, compactado e criptografado. Ficam as 5 mais recentes, uma por dia de 7 dias, uma por semana de 4 semanas e uma por mês de 3 meses.</p>
    <form on:submit|preventDefault={save}>
      <label>Pasta de destino no servidor
        <input class="vl-input" bind:value={form.location} autocomplete="off" autocapitalize="none" spellcheck="false" disabled={busy} />
      </label>
      <label>Cópia externa (opcional)
        <input class="vl-input" bind:value={form.mirror} placeholder="Ex.: /mnt/usb/verticelab" autocomplete="off" autocapitalize="none" spellcheck="false" disabled={busy} />
      </label>
      <label class="hour">Horário
        <select class="vl-input" bind:value={form.hour} disabled={busy}>{#each HOURS as h (h)}<option value={h}>{String(h).padStart(2, '0')}:00</option>{/each}</select>
      </label>
      <button class="vl-btn" disabled={busy}>Salvar</button>
    </form>
    <p class="muted">Para as cópias resistirem a uma falha do disco, use uma pasta em outro disco, como um HD externo já montado. Ao trocar de pasta, as cópias antigas ficam na anterior.</p>
    <p class="muted">A cópia externa é uma segunda cópia do repositório, feita depois de cada backup. Ela não apaga nada no destino externo, e o backup continua valendo mesmo se ela falhar.</p>
    {#if message}<p class="ok" role="status">{message}</p>{/if}
    {#if error}<p class="error" role="alert">{error}</p>{/if}

    <h4>Agenda</h4>
    <p>{scheduled ? `${scheduled} de ${view.apps.length} apps com agenda.` : 'Nenhum app com agenda.'} Cada app para por alguns instantes durante a cópia.</p>
    <div class="row">
      {#each FREQUENCIES as f (f.id)}
        <button class="vl-btn vl-btn-sm" type="button" disabled={busy || !view.apps.length} on:click={() => scheduleAll(f.id)}>{f.id === 'off' ? 'Desligar em todos' : `${f.label}, em todos`}</button>
      {/each}
    </div>
    <ul>
      {#each view.apps as a (a.app)}
        {@const s = backupState(a)}
        <li><button type="button" on:click={() => open(a.app)}>
          <span class="who"><strong>{a.app}</strong><small>{s.detail}</small></span>
          <small>{FREQUENCIES.find((f) => f.id === a.frequency)?.label}</small>
          <span class="vl-badge vl-badge-{s.tone}">{s.label}</span>
        </button></li>
      {:else}
        <li class="muted">Nenhum app instalado.</li>
      {/each}
    </ul>
  {/if}
</div>

{#if view}
  <div class="panel vl-glass">
    <h3><KeyRound size={16} /> Chave de recuperação</h3>
    {#if view.settings.ready}
      <p>Sem esta chave ninguém abre as cópias, nem você. Guarde-a fora deste servidor, por exemplo no seu gerenciador de senhas.</p>
      {#if key}<p><code>{key}</code></p><div><button class="vl-btn vl-btn-sm" type="button" on:click={() => (key = '')}>Esconder</button></div>
      {:else}<div><button class="vl-btn vl-btn-sm" type="button" on:click={() => { asking = true; keyError = ''; }}>Mostrar a chave</button></div>{/if}
    {:else}
      <p>A chave é criada no primeiro backup. Se já existem cópias em <code>{view.settings.location}</code>, feitas antes de reinstalar o servidor, informe a chave delas.</p>
      <form on:submit|preventDefault={connect}>
        <label>Chave das cópias existentes <input class="vl-input" type="password" autocomplete="off" bind:value={typedKey} disabled={busy} /></label>
        <button class="vl-btn" disabled={busy || !typedKey}>Ligar</button>
      </form>
    {/if}
  </div>
{/if}

{#if asking}
  <PasswordDialog title="Mostrar a chave de recuperação" text="Quem tem esta chave e os arquivos do backup lê os dados dos seus apps." button="Mostrar" {busy} error={keyError} onConfirm={reveal} onCancel={() => (asking = false)} />
{/if}

<style>
  .panel { padding: 18px; border-radius: var(--vl-radius-lg); display: flex; flex-direction: column; gap: 12px; }
  h3 { margin: 0; display: flex; align-items: center; gap: 8px; font-size: 15px; }
  h4 { margin: 8px 0 0; font-size: 13px; }
  p { margin: 0; font-size: 14px; overflow-wrap: anywhere; }
  .muted, small { font-size: 13px; color: var(--vl-text-muted); }
  .ok { color: var(--vl-green); }
  .error { color: var(--vl-red); }
  form { display: flex; align-items: flex-end; flex-wrap: wrap; gap: 10px; }
  form label { flex: 1 1 220px; display: flex; flex-direction: column; gap: 6px; font-size: 13px; color: var(--vl-text-muted); }
  form .hour { flex: 0 0 110px; }
  .row { display: flex; flex-wrap: wrap; gap: 8px; }
  ul { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 6px; }
  li button { width: 100%; display: flex; align-items: center; gap: 10px; padding: 9px 10px; border: 1px solid var(--vl-border); border-radius: 10px; background: none; color: var(--vl-text); font: inherit; text-align: left; cursor: pointer; }
  li button:hover { background: var(--vl-surface-hover); }
  .who { flex: 1 1 0; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
  .who strong { font-size: 13px; }
  .who small { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
</style>
