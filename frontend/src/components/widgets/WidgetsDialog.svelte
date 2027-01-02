<script>
  // Adiciona, ordena e remove os widgets do Início. Com city, só troca a cidade daquele widget.
  import { ArrowDown, ArrowUp, Clock, CloudSun, Container, Hourglass, Activity, CalendarDays, Gamepad2, BellRing, Coins, QrCode, Image as ImageIcon, Link, ListChecks, Timer, ListTodo, Tag, Maximize2, Minimize2, Rss, StickyNote, Trash2 } from 'lucide-svelte';
  import Modal from '../Modal.svelte';
  import CityPicker from './CityPicker.svelte';
  import { apiPost } from '../../lib/api.js';
  import { containers, routes, widgets } from '../../lib/live.js';
  import { noteText } from '../../lib/notes.js';
  import { t, locale, DICT } from '../../lib/i18n.js';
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
    ['service', $t('hm.wd.services'), $routes.data?.routes ?? []],
  ];

  const ADD = [['weather', 'hm.wd.kind.weather', CloudSun], ['notes', 'hm.wd.kind.notes', StickyNote], ['clock', 'hm.wd.kind.clock', Clock], ['countdown', 'hm.wd.kind.countdown', Hourglass], ['feed', 'hm.wd.kind.feed', Rss], ['minecraft', 'hm.wd.kind.minecraft', Gamepad2], ['trello', 'hm.wd.kind.trello', ListTodo], ['uptime-kuma', 'hm.wd.kind.kuma', Activity], ['calendar', 'hm.wd.kind.calendar', CalendarDays], ['link', 'hm.wd.kind.link', Link], ['tasks', 'hm.wd.kind.tasks', ListChecks], ['pomodoro', 'hm.wd.kind.pomodoro', Timer], ['image', 'hm.wd.kind.image', ImageIcon], ['alerts', 'hm.wd.kind.alerts', BellRing], ['rates', 'hm.wd.kind.rates', Coins], ['qrcode', 'hm.wd.kind.qrcode', QrCode], ['vikunja', 'hm.wd.kind.vikunja', ListTodo], ['github', 'hm.wd.kind.github', Tag], ['status', 'hm.wd.kind.status', Container]];
  // Título padrão gravado em português acompanha o idioma; título da pessoa fica.
  const defaultTitle = (w) => ({ tasks: 'hm.wd.tasksTitle', alerts: 'hm.wd.kind.alerts', rates: 'hm.wd.ratesTitle' })[w.kind];
  const label = (w) => (w.kind === 'weather' ? $t('hm.wd.weatherIn').replace('{place}', w.place.name)
    : w.kind === 'clock' ? $t('hm.wd.kind.clock')
    : (defaultTitle(w) && (!w.title || w.title === DICT['pt-BR'][defaultTitle(w)]) ? $t(defaultTitle(w)) : w.title)
      || (w.kind === 'notes' ? $t('hm.wd.kind.notes') : $t('hm.wd.countdownShort')));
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
    if (kind === 'notes' || kind === 'clock' || kind === 'tasks' || kind === 'pomodoro' || kind === 'alerts' || kind === 'rates') return add({ kind, title: { tasks: $t('hm.wd.tasksTitle'), pomodoro: $t('hm.wd.kind.pomodoro'), alerts: $t('hm.wd.kind.alerts'), rates: $t('hm.wd.ratesTitle') }[kind] ?? '' });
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
  <Modal title={$t('hm.wd.changeCity')} {onClose}>
    <CityPicker onPick={changeCity} {busy} />
    {#if error}<p class="error" role="alert">{error}</p>{/if}
  </Modal>
{:else}
  <Modal title={$t('widgets.title')} {onClose}>
    <div class="body">
      <h3>{$t('common.add')}</h3>
      <div class="add">
        {#each ADD as [kind, name, Icon]}
          <button type="button" class="vl-btn" disabled={busy || full} aria-expanded={kind === 'notes' ? undefined : adding === kind} on:click={() => choose(kind)}><Icon size={16} /> {$t(name)}</button>
        {/each}
      </div>
      {#if full}<p>{$t('hm.wd.full').replace('{count}', list.length.toLocaleString($locale))}</p>{/if}
      {#if adding === 'trello'}
        <form on:submit|preventDefault={() => add({ kind: 'trello', title: trelloTitle, target: trelloList })}>
          <input class="vl-input" aria-label={$t('hm.wd.widgetName')} maxlength="60" placeholder={$t('hm.wd.trelloNamePlaceholder')} bind:value={trelloTitle} />
          <input class="vl-input" aria-label={$t('hm.wd.trelloListId')} placeholder={$t('hm.wd.trelloListPlaceholder')} bind:value={trelloList} />
          <small class="muted">{$t('hm.wd.trelloHelp')}</small>
          <button class="vl-btn vl-btn-primary" disabled={busy || !trelloList.trim()}>{$t('hm.wd.createTrello')}</button>
        </form>
      {/if}
      {#if adding === 'github'}
        <form on:submit|preventDefault={() => add({ kind: 'github', title: githubTitle, target: githubRepo })}>
          <input class="vl-input" aria-label={$t('hm.wd.widgetName')} maxlength="60" placeholder={$t('hm.wd.githubNamePlaceholder')} bind:value={githubTitle} />
          <input class="vl-input" aria-label={$t('hm.wd.githubRepo')} placeholder={$t('hm.wd.githubRepoPlaceholder')} bind:value={githubRepo} />
          <small class="muted">{$t('hm.wd.githubHelp')}</small>
          <button class="vl-btn vl-btn-primary" disabled={busy || !githubRepo.trim()}>{$t('hm.wd.createGithub')}</button>
        </form>
      {/if}
      {#if adding === 'countdown'}
        <form on:submit|preventDefault={() => add({ kind: 'countdown', title: countdownTitle, target: countdownWhen })}>
          <input class="vl-input" aria-label={$t('hm.wd.countdownName')} maxlength="60" placeholder={$t('hm.wd.countdownNamePlaceholder')} bind:value={countdownTitle} />
          <input class="vl-input" type="datetime-local" aria-label={$t('hm.wd.countdownWhen')} bind:value={countdownWhen} />
          <button class="vl-btn vl-btn-primary" disabled={busy || !countdownWhen}>{$t('hm.wd.createCountdown')}</button>
        </form>
      {:else if adding === 'feed'}
        <form on:submit|preventDefault={() => add({ kind: 'feed', title: feedTitle, target: feedUrl })}>
          <input class="vl-input" type="url" aria-label={$t('hm.wd.feedAddress')} placeholder="https://site.com/feed.xml" maxlength="500" bind:value={feedUrl} />
          <input class="vl-input" aria-label={$t('hm.wd.feedName')} maxlength="60" placeholder={$t('hm.wd.nameOptional')} bind:value={feedTitle} />
          <button class="vl-btn vl-btn-primary" disabled={busy || !feedUrl.trim()}>{$t('hm.wd.addFeed')}</button>
        </form>
      {:else if adding === 'minecraft'}
        <form on:submit|preventDefault={() => add({ kind: 'minecraft', title: feedTitle, target: feedUrl })}>
          <input class="vl-input" aria-label={$t('hm.wd.minecraftAddress')} placeholder={$t('hm.wd.minecraftAddressPlaceholder')} maxlength="100" bind:value={feedUrl} />
          <input class="vl-input" aria-label={$t('hm.wd.minecraftName')} maxlength="60" placeholder={$t('hm.wd.nameOptional')} bind:value={feedTitle} />
          <button class="vl-btn vl-btn-primary" disabled={busy || !feedUrl.trim()}>{$t('hm.wd.addServer')}</button>
        </form>
      {:else if adding === 'uptime-kuma'}
        <form on:submit|preventDefault={() => add({ kind: 'uptime-kuma', title: feedTitle, target: feedUrl })}>
          <input class="vl-input" type="url" aria-label={$t('hm.wd.kumaAddress')} placeholder={$t('hm.wd.kumaAddressPlaceholder')} maxlength="500" bind:value={feedUrl} />
          <input class="vl-input" aria-label={$t('hm.wd.kumaName')} maxlength="60" placeholder={$t('hm.wd.nameOptional')} bind:value={feedTitle} />
          <button class="vl-btn vl-btn-primary" disabled={busy || !feedUrl.trim()}>{$t('hm.wd.addStatus')}</button>
        </form>
      {:else if adding === 'calendar'}
        <form on:submit|preventDefault={() => add({ kind: 'calendar', title: feedTitle, target: feedUrl })}>
          <input class="vl-input" type="url" aria-label={$t('hm.wd.calendarAddress')} placeholder="https://site.com/agenda.ics" maxlength="500" bind:value={feedUrl} />
          <input class="vl-input" aria-label={$t('hm.wd.calendarName')} maxlength="60" placeholder={$t('hm.wd.nameOptional')} bind:value={feedTitle} />
          <button class="vl-btn vl-btn-primary" disabled={busy || !feedUrl.trim()}>{$t('hm.wd.addCalendar')}</button>
        </form>
      {:else if adding === 'link'}
        <form on:submit|preventDefault={() => add({ kind: 'link', title: feedTitle, target: feedUrl })}>
          <input class="vl-input" type="url" aria-label={$t('hm.wd.linkAddress')} placeholder={$t('hm.wd.linkAddressPlaceholder')} maxlength="500" bind:value={feedUrl} />
          <input class="vl-input" aria-label={$t('hm.wd.linkName')} maxlength="60" placeholder={$t('hm.wd.nameOptional')} bind:value={feedTitle} />
          <button class="vl-btn vl-btn-primary" disabled={busy || !feedUrl.trim()}>{$t('hm.wd.addLink')}</button>
        </form>
      {:else if adding === 'image'}
        <form on:submit|preventDefault={() => add({ kind: 'image', title: feedTitle, target: feedUrl })}>
          <input class="vl-input" type="url" aria-label={$t('hm.wd.imageAddress')} placeholder={$t('hm.wd.imageAddressPlaceholder')} maxlength="500" bind:value={feedUrl} />
          <input class="vl-input" aria-label={$t('hm.wd.imageCaption')} maxlength="60" placeholder={$t('hm.wd.imageCaptionPlaceholder')} bind:value={feedTitle} />
          <button class="vl-btn vl-btn-primary" disabled={busy || !feedUrl.trim()}>{$t('hm.wd.addImage')}</button>
        </form>
      {:else if adding === 'qrcode'}
        <form on:submit|preventDefault={() => add({ kind: 'qrcode', title: feedTitle, target: feedUrl })}>
          <input class="vl-input" aria-label={$t('hm.wd.qrText')} placeholder={$t('hm.wd.qrTextPlaceholder')} maxlength="300" bind:value={feedUrl} />
          <input class="vl-input" aria-label={$t('hm.wd.qrName')} maxlength="60" placeholder={$t('hm.wd.nameOptional')} bind:value={feedTitle} />
          <button class="vl-btn vl-btn-primary" disabled={busy || !feedUrl.trim()}>{$t('hm.wd.createQr')}</button>
        </form>
      {:else if adding === 'vikunja'}
        <form on:submit|preventDefault={() => add({ kind: 'vikunja', title: feedTitle, target: feedUrl })}>
          <input class="vl-input" type="url" aria-label={$t('hm.wd.vikunjaAddress')} placeholder={$t('hm.wd.vikunjaAddressPlaceholder')} maxlength="500" bind:value={feedUrl} />
          <input class="vl-input" aria-label={$t('hm.wd.widgetName')} maxlength="60" placeholder={$t('hm.wd.nameOptional')} bind:value={feedTitle} />
          <button class="vl-btn vl-btn-primary" disabled={busy || !feedUrl.trim()}>{$t('hm.wd.addProject')}</button>
        </form>
      {:else if adding === 'weather'}
        <div><CityPicker onPick={(place) => add({ kind: 'weather', place })} {busy} /></div>
      {:else if adding === 'status'}
        <form on:submit|preventDefault={() => add({ kind: target.slice(0, target.indexOf(':')), target: target.slice(target.indexOf(':') + 1) })}>
          <select class="vl-input" aria-label={$t('hm.wd.kind.status')} bind:value={target}>
            <option value="">{$t('hm.wd.chooseTarget')}</option>
            {#each groups as [kind, name, items]}
              {#if items.length}<optgroup label={name}>{#each items as i}<option value={`${kind}:${i.name}`}>{i.name}</option>{/each}</optgroup>{/if}
            {/each}
          </select>
          <button class="vl-btn vl-btn-primary" disabled={busy || !target}>{$t('common.add')}</button>
        </form>
      {/if}
      {#if error}<p class="error" role="alert">{error}</p>{/if}

      <h3>{$t('hm.wd.onHome')}</h3>
      <ul>
        {#each list as w, i (w.id)}
          <li>
            <svelte:component this={icon(w)} size={16} />
            <span>{label(w)}</span>
            <button type="button" class="vl-icon-btn" aria-label={$t('hm.wd.fullWidth').replace('{name}', label(w))} aria-pressed={w.span === 2} disabled={busy} on:click={() => setSpan(w)}>{#if w.span === 2}<Minimize2 size={16} />{:else}<Maximize2 size={16} />{/if}</button>
            <button type="button" class="vl-icon-btn" aria-label={$t('hm.wd.moveUp').replace('{name}', label(w))} disabled={busy || i === 0} on:click={() => move(i, -1)}><ArrowUp size={16} /></button>
            <button type="button" class="vl-icon-btn" aria-label={$t('hm.wd.moveDown').replace('{name}', label(w))} disabled={busy || i === list.length - 1} on:click={() => move(i, 1)}><ArrowDown size={16} /></button>
            <button type="button" class="vl-icon-btn" aria-label={$t('hm.wd.removeWidget').replace('{name}', label(w))} disabled={busy} on:click={() => remove(w)}><Trash2 size={16} /></button>
            {#if removing === w.id}
              <div class="confirm" role="alert">
                <span>{$t('hm.wd.noteDeleteWarn')}</span>
                <button type="button" class="vl-btn vl-btn-sm vl-btn-danger" disabled={busy} on:click={() => remove(w)}>{$t('hm.wd.deleteNote')}</button>
                <button type="button" class="vl-btn vl-btn-sm" on:click={() => (removing = null)}>{$t('hm.wd.cancel')}</button>
              </div>
            {/if}
          </li>
        {:else}
          <li><p>{$t('hm.wd.none')}</p></li>
        {/each}
      </ul>
      <p>{$t('hm.wd.accountNote')}</p>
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
