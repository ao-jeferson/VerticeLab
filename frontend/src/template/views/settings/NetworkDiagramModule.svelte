<script>
  // Configurações > Rede: cadastra modem, roteador, switch, computadores e placas, e desenha como estão ligados.
  // O painel não enxerga esses aparelhos; quem informa é o administrador. Só admin salva.
  import { onMount } from 'svelte';
  import { Plus, Trash2 } from 'lucide-svelte';
  import { api, apiPost } from '../../../lib/api.js';
  import { layoutDiagram, NODE_W, NODE_H, GAP_X, GAP_Y } from '../../../lib/network-diagram.js';

  export let onError = () => {};
  export let onInfo = () => {};

  let kinds = {};
  let devices = [];
  let saved = '[]';
  let busy = false;
  let draft = { name: '', kind: 'computer', ip: '', parent: '', note: '' };
  let selected = '';

  $: picked = devices.find((d) => d.id === selected) ?? null;
  $: usedKinds = [...new Set(devices.map((d) => d.kind))];

  $: layout = layoutDiagram(devices);
  $: dirty = JSON.stringify(devices) !== saved;
  $: width = layout.columns * (NODE_W + GAP_X) + GAP_X;
  $: height = layout.levels * (NODE_H + GAP_Y) + GAP_Y;
  $: pos = Object.fromEntries(layout.nodes.map((n) => [n.id, { x: GAP_X / 2 + n.x * (NODE_W + GAP_X), y: GAP_Y / 2 + n.y * (NODE_H + GAP_Y) }]));
  $: nameOf = Object.fromEntries(devices.map((d) => [d.id, d.name]));

  const short = (text, max = 24) => (text.length > max ? `${text.slice(0, max - 1)}…` : text);
  const newId = () => crypto.randomUUID().replace(/-/g, '').slice(0, 12);

  async function load() {
    try {
      const data = await api('/api/network/diagram');
      kinds = data.kinds;
      devices = data.devices;
      saved = JSON.stringify(devices);
    } catch (e) {
      onError(e.message);
    }
  }

  function add() {
    const name = draft.name.trim();
    if (!name) {
      onError('Dê um nome ao dispositivo.');
      return;
    }
    devices = [...devices, { id: newId(), name, kind: draft.kind, ip: draft.ip.trim(), parent: draft.parent, note: draft.note.trim() }];
    draft = { ...draft, name: '', ip: '', note: '' };
  }

  // Quem dependia do dispositivo removido sobe para o topo, para não sumir do diagrama.
  function remove(id) {
    if (selected === id) selected = '';
    devices = devices.filter((d) => d.id !== id).map((d) => (d.parent === id ? { ...d, parent: '' } : d));
  }

  function setParent(id, parent) {
    devices = devices.map((d) => (d.id === id ? { ...d, parent } : d));
  }

  async function save() {
    busy = true;
    try {
      const data = await apiPost('/api/network/diagram', { devices }, 'PUT');
      devices = data.devices;
      saved = JSON.stringify(devices);
      onInfo('Diagrama de rede salvo.');
    } catch (e) {
      onError(e.message);
    } finally {
      busy = false;
    }
  }

  // Quem pode ser pai de um dispositivo: qualquer outro que não seja ele nem um descendente dele.
  function candidates(id) {
    const below = new Set([id]);
    let grew = true;
    while (grew) {
      grew = false;
      for (const d of devices) {
        if (!below.has(d.id) && below.has(d.parent)) {
          below.add(d.id);
          grew = true;
        }
      }
    }
    return devices.filter((d) => !below.has(d.id));
  }

  onMount(load);
</script>

<section class="card vl-glass" aria-labelledby="network-title">
  <div class="head">
    <div>
      <h2 id="network-title">Diagrama de rede</h2>
      <p>Cadastre os aparelhos e escolha de quem cada um depende. Ex.: o computador depende do roteador, o roteador do modem.</p>
    </div>
    <button type="button" class="vl-btn vl-btn-primary" disabled={busy || !dirty} on:click={save}>Salvar diagrama</button>
  </div>

  <form class="draft" on:submit|preventDefault={add}>
    <label>Nome <input bind:value={draft.name} maxlength="40" placeholder="Ex.: Roteador da sala" /></label>
    <label>Tipo
      <select bind:value={draft.kind}>
        {#each Object.entries(kinds) as [value, label]}<option {value}>{label}</option>{/each}
      </select>
    </label>
    <label>IP (opcional) <input bind:value={draft.ip} placeholder="192.168.0.1" inputmode="decimal" /></label>
    <label>Depende de
      <select bind:value={draft.parent}>
        <option value="">Ninguém (topo)</option>
        {#each devices as d (d.id)}<option value={d.id}>{d.name}</option>{/each}
      </select>
    </label>
    <label class="note">Observação (opcional) <input bind:value={draft.note} maxlength="120" /></label>
    <button type="submit" class="vl-btn"><Plus size={15} /> Adicionar</button>
  </form>

  {#if devices.length}
    <ul class="devices">
      {#each devices as d (d.id)}
        <li>
          <span class="name">{d.name}</span>
          <span class="kind">{kinds[d.kind] ?? d.kind}{d.ip ? ` · ${d.ip}` : ''}</span>
          <label class="pick">Depende de {d.name}
            <select value={d.parent} on:change={(e) => setParent(d.id, e.currentTarget.value)}>
              <option value="">Ninguém (topo)</option>
              {#each candidates(d.id) as p (p.id)}<option value={p.id}>{p.name}</option>{/each}
            </select>
          </label>
          <button type="button" class="vl-btn icon" aria-label="Remover {d.name}" on:click={() => remove(d.id)}><Trash2 size={14} /></button>
        </li>
      {/each}
    </ul>
  {:else}
    <p class="hint">Nenhum dispositivo cadastrado ainda.</p>
  {/if}

  {#if devices.length}
    <div class="diagram" role="img" aria-label="Diagrama com {devices.length} dispositivo(s)">
      <svg viewBox="0 0 {width} {height}" width={width} height={height}>
        {#each layout.nodes.filter((n) => n.parent && pos[n.parent]) as n (n.id)}
          {@const a = pos[n.parent]}
          {@const b = pos[n.id]}
          <path
            d="M {a.x + NODE_W / 2} {a.y + NODE_H} V {(a.y + NODE_H + b.y) / 2} H {b.x + NODE_W / 2} V {b.y}"
            class="link"
          />
        {/each}
        {#each layout.nodes as n (n.id)}
          <g transform="translate({pos[n.id].x} {pos[n.id].y})" class="node kind-{n.kind}" class:selected={selected === n.id} role="button" tabindex="0" aria-label="Ver {n.name}" on:click={() => (selected = n.id)} on:keydown={(e) => e.key === 'Enter' && (selected = n.id)}>
            <rect width={NODE_W} height={NODE_H} rx="10" />
            <text x="12" y="26" class="title">{short(n.name)}</text>
            <text x="12" y="46" class="sub">{kinds[n.kind] ?? n.kind}{n.ip ? ` · ${n.ip}` : ''}</text>
          </g>
        {/each}
      </svg>
    </div>

    <div class="legend" aria-label="Legenda">
      {#each usedKinds as k (k)}<span class="kind-{k}"><i></i>{kinds[k] ?? k}</span>{/each}
    </div>

    {#if picked}
      <dl class="detail" aria-live="polite">
        <div><dt>Nome</dt><dd>{picked.name}</dd></div>
        <div><dt>Tipo</dt><dd>{kinds[picked.kind] ?? picked.kind}</dd></div>
        <div><dt>IP</dt><dd>{picked.ip || '—'}</dd></div>
        <div><dt>Depende de</dt><dd>{picked.parent ? nameOf[picked.parent] ?? '—' : 'Ninguém (topo)'}</dd></div>
        {#if picked.note}<div><dt>Observação</dt><dd>{picked.note}</dd></div>{/if}
      </dl>
    {/if}
  {/if}
</section>

<style>
  .card { padding: 18px; border-radius: var(--vl-radius-lg); display: flex; flex-direction: column; gap: 14px; }
  .head { display: flex; justify-content: space-between; gap: 12px; align-items: flex-start; flex-wrap: wrap; }
  h2 { margin: 0; font-size: 17px; }
  .head p, .hint { margin: 4px 0 0; font-size: 13px; color: var(--vl-text-muted); }
  .draft { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 10px; align-items: end; }
  .draft label, .pick { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: var(--vl-text-muted); }
  .draft .note { grid-column: span 2; }
  input, select { font: inherit; font-size: 13px; padding: 7px 9px; border-radius: 8px; border: 1px solid var(--vl-border); background: var(--vl-surface); color: var(--vl-text); min-width: 0; }
  .devices { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 6px; }
  .devices li { display: grid; grid-template-columns: minmax(0, 1.2fr) minmax(0, 1fr) minmax(0, 1fr) auto; gap: 10px; align-items: center; font-size: 13px; }
  .devices .name { font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .devices .kind { color: var(--vl-text-muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .pick { margin: 0; }
  .diagram { overflow-x: auto; }
  svg { display: block; max-width: 100%; height: auto; }
  .link { fill: none; stroke: var(--vl-text-muted); stroke-width: 1.5; }
  .node rect { fill: var(--vl-surface); stroke: var(--vl-border); stroke-width: 1.5; }
  .node .title { font-size: 14px; font-weight: 600; fill: var(--vl-text); }
  .node .sub { font-size: 11px; fill: var(--vl-text-muted); }
  .node { cursor: pointer; }
  .node:focus-visible rect { outline: 2px solid var(--vl-accent); }
  .node.selected rect { stroke: var(--vl-accent); stroke-width: 2.5; }
  .node.kind-internet rect, .node.kind-modem rect { stroke: var(--vl-accent); }
  .node.kind-server rect { fill: var(--vl-accent-soft); }
  .legend { display: flex; flex-wrap: wrap; gap: 12px; font-size: 12px; color: var(--vl-text-muted); }
  .legend span { display: inline-flex; align-items: center; gap: 6px; }
  .legend i { width: 10px; height: 10px; border-radius: 3px; border: 1.5px solid var(--vl-border); background: var(--vl-surface); }
  .legend .kind-internet i, .legend .kind-modem i { border-color: var(--vl-accent); }
  .detail { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 10px; margin: 0; font-size: 13px; }
  .detail dt { font-size: 12px; color: var(--vl-text-muted); }
  .detail dd { margin: 2px 0 0; }
  @media (max-width: 700px) {
    .devices li { grid-template-columns: minmax(0, 1fr) auto; }
    .devices .kind, .devices .pick { grid-column: 1 / -1; }
  }
</style>
