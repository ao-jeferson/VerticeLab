<script>
  // Adiciona, ordena e remove os widgets do Início. Com city, só troca a cidade daquele widget.
  import { ArrowDown, ArrowUp, Clock, CloudSun, Container, Hourglass, Activity, CalendarDays, Gamepad2, BellRing, Coins, QrCode, Image as ImageIcon, Link, ListChecks, Timer, ListTodo, Tag, Maximize2, Minimize2, Rss, StickyNote, Trash2 } from 'lucide-svelte';
  import Modal from '../Modal.svelte';
  import CityPicker from './CityPicker.svelte';
  import { apiPost } from '../../lib/api.js';
  import { containers, routes, widgets } from '../../lib/live.js';
  import { noteText } from '../../lib/notes.js';
  export let city = null;
  export let onClose = () => {};

  let adding = '';
  let target = '';
  let countdownTitle = '';
  let countdownWhen = '';
  let feedUrl = '';
  let feedTitle = '';
  let trelloTitle = '';
  let trelloList = '';
  let githubTitle = '';
  let githubRepo = '';
  let removing = null;
  let busy = false;
  let error = '';
  // A leitura periódica zera data quando falha: a lista continua na tela.
  let list = [];
  $: if ($widgets.data) list = $widgets.data.widgets;
  $: full = list.length >= ($widgets.data?.max_items ?? Infinity);
  $: groups = [
    ['container', 'Containers', $containers.data?.containers ?? []],
    ['service', 'Serviços', $routes.data?.routes ?? []],
  ];

  const ADD = [['weather', 'Tempo', CloudSun], ['notes', 'Bloco de notas', StickyNote], ['clock', 'Relógio', Clock], ['countdown', 'Contagem regressiva', Hourglass], ['feed', 'Feed RSS', Rss], ['minecraft', 'Servidor Minecraft', Gamepad2], ['trello', 'Trello: cartões de uma lista', ListTodo], ['uptime-kuma', 'Status (Uptime Kuma)', Activity], ['calendar', 'Calendário (.ics)', CalendarDays], ['link', 'Link rápido', Link], ['tasks', 'Lista de tarefas', ListChecks], ['pomodoro', 'Pomodoro', Timer], ['image', 'Imagem', ImageIcon], ['alerts', 'Alertas recentes', BellRing], ['rates', 'Cotações (dólar, euro, libra)', Coins], ['qrcode', 'QR code', QrCode], ['vikunja', 'Tarefas do Vikunja', ListTodo], ['github', 'GitHub: última versão', Tag], ['status', 'Container ou serviço', Container]];
  const label = (w) => (w.kind === 'weather' ? `Tempo em ${w.place.name}` : w.kind === 'clock' ? 'Relógio' : w.title || (w.kind === 'notes' ? 'Bloco de notas' : 'Contagem'));
  const icon = (w) => ADD.find(([kind]) => kind === w.kind)?.[2] ?? Container;

  async function run(action) {
    busy = true; error = '';
    try {
      await action();
      await widgets.refresh();
      return true;
    } catch (e) { error = e.message; return false; } finally { busy = false; }
  }

  async function add(body) {
    if (await run(() => apiPost('/api/widgets', body))) { adding = ''; target = ''; }
  }

  async function changeCity(place) {
    if (await run(() => apiPost(`/api/widgets/${city}/place`, place, 'PUT'))) onClose();
  }

  function choose(kind) {
    error = '';
    if (kind === 'notes' || kind === 'clock' || kind === 'tasks' || kind === 'pomodoro' || kind === 'alerts' || kind === 'rates') return add({ kind, title: { tasks: 'Tarefas', pomodoro: 'Pomodoro', alerts: 'Alertas recentes', rates: 'Cotações' }[kind] ?? '' });
    adding = adding === kind ? '' : kind;
  }

  // Linha inteira ou normal: o widget ocupa a largura toda do Início, ou uma coluna.
  function setSpan(w) {
    return run(() => apiPost(`/api/widgets/${w.id}/span`, { span: (w.span ?? 1) === 2 ? 1 : 2 }, 'PUT'));
  }

  function move(index, step) {
    const ids = list.map((w) => w.id);
    [ids[index], ids[index + step]] = [ids[index + step], ids[index]];
    return run(() => apiPost('/api/widgets/order', { ids }, 'PUT'));
  }

  async function remove(w) {
    // Só a nota com texto pede confirmação: o resto se recria em um toque.
    if (w.kind === 'notes' && noteText(w).trim() && removing !== w.id) { removing = w.id; return; }
    if (await run(() => apiPost(`/api/widgets/${w.id}`, {}, 'DELETE'))) removing = null;
  }
</script>

{#if city}
  <Modal title="Trocar de cidade" {onClose}>
    <CityPicker onPick={changeCity} {busy} />
    {#if error}<p class="error" role="alert">{error}</p>{/if}
  </Modal>
{:else}
  <Modal title="Widgets do Início" {onClose}>
    <div class="body">
      <h3>Adicionar</h3>
      <div class="add">
        {#each ADD as [kind, name, Icon]}
          <button type="button" class="vl-btn" disabled={busy || full} aria-expanded={kind === 'notes' ? undefined : adding === kind} on:click={() => choose(kind)}><Icon size={16} /> {name}</button>
        {/each}
      </div>
      {#if full}<p>Você chegou ao limite de {list.length} widgets. Remova um para adicionar outro.</p>{/if}
      {#if adding === 'trello'}
        <form on:submit|preventDefault={() => add({ kind: 'trello', title: trelloTitle, target: trelloList })}>
          <input class="vl-input" aria-label="Nome do widget" maxlength="60" placeholder="Ex.: Tarefas da semana" bind:value={trelloTitle} />
          <input class="vl-input" aria-label="ID da lista do Trello" placeholder="ID da lista (24 caracteres)" bind:value={trelloList} />
          <small class="muted">A chave e o token do Trello ficam em Configurações &gt; Variáveis &gt; Chaves e credenciais.</small>
          <button class="vl-btn vl-btn-primary" disabled={busy || !trelloList.trim()}>Criar widget do Trello</button>
        </form>
      {/if}
      {#if adding === 'github'}
        <form on:submit|preventDefault={() => add({ kind: 'github', title: githubTitle, target: githubRepo })}>
          <input class="vl-input" aria-label="Nome do widget" maxlength="60" placeholder="Ex.: Versão do VerticeLab" bind:value={githubTitle} />
          <input class="vl-input" aria-label="Repositório do GitHub" placeholder="dono/repositório" bind:value={githubRepo} />
          <small class="muted">Repositórios públicos não precisam de chave. Um token opcional fica em Configurações &gt; Variáveis &gt; Chaves e credenciais (github_widget_token).</small>
          <button class="vl-btn vl-btn-primary" disabled={busy || !githubRepo.trim()}>Criar widget do GitHub</button>
        </form>
      {/if}
      {#if adding === 'countdown'}
        <form on:submit|preventDefault={() => add({ kind: 'countdown', title: countdownTitle, target: countdownWhen })}>
          <input class="vl-input" aria-label="Nome da contagem" maxlength="60" placeholder="Ex.: Férias" bind:value={countdownTitle} />
          <input class="vl-input" type="datetime-local" aria-label="Data e hora da contagem" bind:value={countdownWhen} />
          <button class="vl-btn vl-btn-primary" disabled={busy || !countdownWhen}>Criar contagem</button>
        </form>
      {:else if adding === 'feed'}
        <form on:submit|preventDefault={() => add({ kind: 'feed', title: feedTitle, target: feedUrl })}>
          <input class="vl-input" type="url" aria-label="Endereço do feed" placeholder="https://site.com/feed.xml" maxlength="500" bind:value={feedUrl} />
          <input class="vl-input" aria-label="Nome do feed" maxlength="60" placeholder="Nome (opcional)" bind:value={feedTitle} />
          <button class="vl-btn vl-btn-primary" disabled={busy || !feedUrl.trim()}>Adicionar feed</button>
        </form>
      {:else if adding === 'minecraft'}
        <form on:submit|preventDefault={() => add({ kind: 'minecraft', title: feedTitle, target: feedUrl })}>
          <input class="vl-input" aria-label="Endereço do servidor" placeholder="mundo.exemplo.com:25565" maxlength="100" bind:value={feedUrl} />
          <input class="vl-input" aria-label="Nome do servidor" maxlength="60" placeholder="Nome (opcional)" bind:value={feedTitle} />
          <button class="vl-btn vl-btn-primary" disabled={busy || !feedUrl.trim()}>Adicionar servidor</button>
        </form>
      {:else if adding === 'uptime-kuma'}
        <form on:submit|preventDefault={() => add({ kind: 'uptime-kuma', title: feedTitle, target: feedUrl })}>
          <input class="vl-input" type="url" aria-label="Endereço da página de status" placeholder="https://kuma.exemplo.com/status/geral" maxlength="500" bind:value={feedUrl} />
          <input class="vl-input" aria-label="Nome da página" maxlength="60" placeholder="Nome (opcional)" bind:value={feedTitle} />
          <button class="vl-btn vl-btn-primary" disabled={busy || !feedUrl.trim()}>Adicionar status</button>
        </form>
      {:else if adding === 'calendar'}
        <form on:submit|preventDefault={() => add({ kind: 'calendar', title: feedTitle, target: feedUrl })}>
          <input class="vl-input" type="url" aria-label="Endereço do calendário .ics" placeholder="https://site.com/agenda.ics" maxlength="500" bind:value={feedUrl} />
          <input class="vl-input" aria-label="Nome do calendário" maxlength="60" placeholder="Nome (opcional)" bind:value={feedTitle} />
          <button class="vl-btn vl-btn-primary" disabled={busy || !feedUrl.trim()}>Adicionar calendário</button>
        </form>
      {:else if adding === 'link'}
        <form on:submit|preventDefault={() => add({ kind: 'link', title: feedTitle, target: feedUrl })}>
          <input class="vl-input" type="url" aria-label="Endereço do link" placeholder="https://exemplo.com" maxlength="500" bind:value={feedUrl} />
          <input class="vl-input" aria-label="Nome do link" maxlength="60" placeholder="Nome (opcional)" bind:value={feedTitle} />
          <button class="vl-btn vl-btn-primary" disabled={busy || !feedUrl.trim()}>Adicionar link</button>
        </form>
      {:else if adding === 'image'}
        <form on:submit|preventDefault={() => add({ kind: 'image', title: feedTitle, target: feedUrl })}>
          <input class="vl-input" type="url" aria-label="Endereço da imagem" placeholder="https://exemplo.com/foto.jpg" maxlength="500" bind:value={feedUrl} />
          <input class="vl-input" aria-label="Legenda da imagem" maxlength="60" placeholder="Legenda (opcional)" bind:value={feedTitle} />
          <button class="vl-btn vl-btn-primary" disabled={busy || !feedUrl.trim()}>Adicionar imagem</button>
        </form>
      {:else if adding === 'qrcode'}
        <form on:submit|preventDefault={() => add({ kind: 'qrcode', title: feedTitle, target: feedUrl })}>
          <input class="vl-input" aria-label="Texto ou endereço do QR code" placeholder="Texto ou endereço" maxlength="300" bind:value={feedUrl} />
          <input class="vl-input" aria-label="Nome do QR code" maxlength="60" placeholder="Nome (opcional)" bind:value={feedTitle} />
          <button class="vl-btn vl-btn-primary" disabled={busy || !feedUrl.trim()}>Criar QR code</button>
        </form>
      {:else if adding === 'vikunja'}
        <form on:submit|preventDefault={() => add({ kind: 'vikunja', title: feedTitle, target: feedUrl })}>
          <input class="vl-input" type="url" aria-label="Endereço do projeto no Vikunja" placeholder="https://vikunja.exemplo.com/projects/3" maxlength="500" bind:value={feedUrl} />
          <input class="vl-input" aria-label="Nome do widget" maxlength="60" placeholder="Nome (opcional)" bind:value={feedTitle} />
          <button class="vl-btn vl-btn-primary" disabled={busy || !feedUrl.trim()}>Adicionar projeto</button>
        </form>
      {:else if adding === 'weather'}
        <div><CityPicker onPick={(place) => add({ kind: 'weather', place })} {busy} /></div>
      {:else if adding === 'status'}
        <form on:submit|preventDefault={() => add({ kind: target.slice(0, target.indexOf(':')), target: target.slice(target.indexOf(':') + 1) })}>
          <select class="vl-input" aria-label="Container ou serviço" bind:value={target}>
            <option value="">Escolha um container ou serviço</option>
            {#each groups as [kind, name, items]}
              {#if items.length}<optgroup label={name}>{#each items as i}<option value={`${kind}:${i.name}`}>{i.name}</option>{/each}</optgroup>{/if}
            {/each}
          </select>
          <button class="vl-btn vl-btn-primary" disabled={busy || !target}>Adicionar</button>
        </form>
      {/if}
      {#if error}<p class="error" role="alert">{error}</p>{/if}

      <h3>No seu Início</h3>
      <ul>
        {#each list as w, i (w.id)}
          <li>
            <svelte:component this={icon(w)} size={16} />
            <span>{label(w)}</span>
            <button type="button" class="vl-icon-btn" aria-label={`Largura total de ${label(w)}`} aria-pressed={w.span === 2} disabled={busy} on:click={() => setSpan(w)}>{#if w.span === 2}<Minimize2 size={16} />{:else}<Maximize2 size={16} />{/if}</button>
            <button type="button" class="vl-icon-btn" aria-label={`Subir ${label(w)}`} disabled={busy || i === 0} on:click={() => move(i, -1)}><ArrowUp size={16} /></button>
            <button type="button" class="vl-icon-btn" aria-label={`Descer ${label(w)}`} disabled={busy || i === list.length - 1} on:click={() => move(i, 1)}><ArrowDown size={16} /></button>
            <button type="button" class="vl-icon-btn" aria-label={`Remover ${label(w)}`} disabled={busy} on:click={() => remove(w)}><Trash2 size={16} /></button>
            {#if removing === w.id}
              <div class="confirm" role="alert">
                <span>O texto desta nota será apagado e não volta.</span>
                <button type="button" class="vl-btn vl-btn-sm vl-btn-danger" disabled={busy} on:click={() => remove(w)}>Apagar a nota</button>
                <button type="button" class="vl-btn vl-btn-sm" on:click={() => (removing = null)}>Cancelar</button>
              </div>
            {/if}
          </li>
        {:else}
          <li><p>Nenhum widget ainda.</p></li>
        {/each}
      </ul>
      <p>Os widgets e as notas são só da sua conta e aparecem em todos os seus aparelhos.</p>
    </div>
  </Modal>
{/if}

<style>
  .body { display: flex; flex-direction: column; gap: 12px; }
  h3 { margin: 0; font-size: 13px; font-weight: 600; }
  p { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
  .error { color: var(--vl-red); }
  .add { display: flex; flex-wrap: wrap; gap: 8px; }
  form { display: flex; flex-wrap: wrap; gap: 8px; }
  form select { flex: 1 1 220px; width: auto; min-width: 0; }
  ul { display: flex; flex-direction: column; margin: 0; padding: 0; list-style: none; }
  li { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; padding: 8px 0; border-bottom: 1px solid var(--vl-border); font-size: 14px; }
  li > span { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  li button:disabled { opacity: 0.4; cursor: not-allowed; }
  .confirm { display: flex; flex: 1 1 100%; flex-wrap: wrap; align-items: center; gap: 8px; color: var(--vl-red); }
  .confirm span { flex: 1 1 200px; }
</style>
