<script>
  // Lista de tarefas pessoal. A lista inteira é salva no servidor a cada mudança.
  import { Plus, Trash2 } from 'lucide-svelte';
  import { apiPost } from '../../lib/api.js';
  import { widgets } from '../../lib/live.js';
  import { t, locale, DICT } from '../../lib/i18n.js';
  export let widget;

  let items = widget.items ?? [];
  let text = '';
  let error = '';

  async function save(next) {
    const before = items;
    items = next;
    try {
      await apiPost(`/api/widgets/${widget.id}/tasks`, { items: next }, 'PUT');
      error = '';
    } catch (e) {
      items = before;
      error = e.message;
    }
  }

  function add(event) {
    event.preventDefault();
    const value = text.trim();
    if (!value) return;
    text = '';
    save([...items, { id: crypto.randomUUID().slice(0, 12), text: value, done: false }]);
  }

  const toggle = (id) => save(items.map((t) => (t.id === id ? { ...t, done: !t.done } : t)));
  const remove = (id) => save(items.filter((t) => t.id !== id));
  const left = () => items.filter((t) => !t.done).length;
  $: title = !widget.title || widget.title === DICT['pt-BR']['hm.wd.tasksTitle'] ? $t('hm.wd.tasksTitle') : widget.title;
</script>

<section class="widget vl-glass" aria-label={$t('hm.w.tasks.aria').replace('{title}', title)}>
  <header><strong>{title}</strong><small>{$t('hm.w.tasks.left').replace('{count}', left().toLocaleString($locale))}</small></header>
  <ul>
    {#each items as task (task.id)}
      <li class:done={task.done}>
        <label><input type="checkbox" checked={task.done} on:change={() => toggle(task.id)} /> <span>{task.text}</span></label>
        <button type="button" class="vl-icon-btn" aria-label={$t('hm.w.tasks.remove').replace('{text}', task.text)} on:click={() => remove(task.id)}><Trash2 size={14} /></button>
      </li>
    {:else}
      <li class="muted">{$t('hm.w.tasks.none')}</li>
    {/each}
  </ul>
  <form on:submit={add}>
    <input class="vl-input" aria-label={$t('hm.w.tasks.new')} maxlength="200" placeholder={$t('hm.w.tasks.new')} bind:value={text} />
    <button type="submit" class="vl-icon-btn" aria-label={$t('hm.w.tasks.add')} disabled={!text.trim()}><Plus size={16} /></button>
  </form>
  {#if error}<p role="alert">{error}</p>{/if}
</section>

<style>
  .widget { display: flex; flex-direction: column; gap: 10px; min-width: 0; padding: 16px; border-radius: 10px; }
  header { display: flex; align-items: center; justify-content: space-between; gap: 8px; font-size: 14px; }
  small { font-size: 12px; color: var(--vl-text-muted); }
  ul { display: grid; gap: 6px; margin: 0; padding: 0; list-style: none; }
  li { display: flex; align-items: center; justify-content: space-between; gap: 8px; min-width: 0; font-size: 13px; }
  label { display: flex; align-items: center; gap: 8px; min-width: 0; }
  label span { overflow-wrap: anywhere; }
  .done span { text-decoration: line-through; color: var(--vl-text-muted); }
  form { display: flex; gap: 6px; }
  form input { flex: 1; min-width: 0; }
  .muted, p { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
</style>
