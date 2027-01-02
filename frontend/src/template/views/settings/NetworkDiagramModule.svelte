<script>
  import { t } from '../../../lib/i18n.js';
  // Configurações > Rede: cadastra modem, roteador, switch, computadores, servidores e suas VMs, e desenha como estão ligados.
  // O painel não enxerga esses aparelhos; quem informa é o administrador. Só admin salva.
  import { onMount } from 'svelte';
  import { Plus, Trash2 } from 'lucide-svelte';
  import { api, apiPost } from '../../../lib/api.js';
  import { layoutDiagram, groupColors, duplicateIps, SPEED_WIDTH, NODE_W, NODE_H, GAP_X, GAP_Y, PORT_ROW_H, PORT_STEP } from '../../../lib/network-diagram.js';

  export let onError = () => {};
  export let onInfo = () => {};

  const SPEEDS = ['100M', '1G', '2.5G', '10G'];
  const INSIDE_KINDS = ['vm', 'container'];

  let kinds = {};
  let devices = [];
  let saved = '[]';
  let busy = false;
  let selected = '';
  let view = 'mapa';
  // IPs ficam ocultos por padrão: a imagem baixada pode ir para fora da rede.
  let showIps = false;
  let svgEl;
  // Arrastar: posição em curso (antes de soltar) e o aparelho que está sendo arrastado.
  let livePos = {};
  let drag = null;
  // Ligar: arrastar a alça de um aparelho até outro faz do outro o seu pai.
  let linkFrom = '';
  let linkPos = null;
  let draft = { name: '', kind: 'computer', ip: '', parent: '', group: '', speed: '', port: '', trunk: false, note: '' };

  $: layout = layoutDiagram(devices);
  $: colors = groupColors(devices);
  $: groups = [...colors.keys()];
  $: dirty = JSON.stringify(devices) !== saved;
  $: dupIps = duplicateIps(devices);
  $: picked = devices.find((d) => d.id === selected) ?? null;
  $: usedKinds = [...new Set(devices.map((d) => d.kind))];
  $: nameOf = Object.fromEntries(devices.map((d) => [d.id, d.name]));
  $: width = layout.columns * (NODE_W + GAP_X) + GAP_X;
  $: levelTop = layout.levelHeights.map((_, lv) => layout.levelHeights.slice(0, lv).reduce((a, h) => a + h + GAP_Y, GAP_Y / 2));
  $: height = levelTop.length ? levelTop[levelTop.length - 1] + layout.levelHeights[layout.levelHeights.length - 1] + GAP_Y / 2 : GAP_Y;
  $: pos = Object.fromEntries(layout.nodes.map((n) => {
    const d = devices.find((x) => x.id === n.id);
    const auto = { x: GAP_X / 2 + n.x * (NODE_W + GAP_X), y: levelTop[n.y] };
    if (livePos[n.id]) return [n.id, livePos[n.id]];
    if (d && d.x != null && d.y != null) return [n.id, { x: d.x, y: d.y }];
    return [n.id, auto];
  }));
  $: extentX = Math.max(width, ...Object.values(pos).map((p) => p.x + NODE_W + GAP_X));
  $: extentY = Math.max(height, ...layout.nodes.map((n) => pos[n.id].y + n.height + GAP_Y / 2));

  const KIND_KEYS = { internet: 'cfg.net.kind.internet', modem: 'cfg.net.kind.modem', router: 'cfg.net.kind.router', switch: 'cfg.net.kind.switch', wifi: 'cfg.net.kind.wifi', server: 'cfg.net.kind.server', computer: 'cfg.net.kind.computer', vm: 'cfg.net.kind.vm', container: 'cfg.net.kind.container', devboard: 'cfg.net.kind.devboard', other: 'cfg.net.kind.other' };
  const kindLabel = (kind) => (KIND_KEYS[kind] ? $t(KIND_KEYS[kind]) : kinds[kind] ?? kind);
  const short = (text, max = 24) => (text.length > max ? `${text.slice(0, max - 1)}…` : text);
  const newId = () => crypto.randomUUID().replace(/-/g, '').slice(0, 12);
  const ipText = (ip) => (showIps ? ip : '•••');
  const colorOf = (group) => colors.get(group) ?? 'var(--vl-border)';
  const widthOf = (speed) => SPEED_WIDTH[speed] ?? 1.4;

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
      onError($t('net.nameRequired'));
      return;
    }
    devices = [...devices, {
      id: newId(), name, kind: draft.kind, ip: draft.ip.trim(), parent: draft.parent,
      group: draft.group.trim(), speed: draft.speed, port: draft.port === '' ? null : Number(draft.port),
      trunk: draft.trunk, note: draft.note.trim(),
    }];
    draft = { ...draft, name: '', ip: '', note: '' };
  }

  // Quem dependia do dispositivo removido sobe para o topo, para não sumir do diagrama.
  function remove(id) {
    if (selected === id) selected = '';
    devices = devices.filter((d) => d.id !== id).map((d) => (d.parent === id ? { ...d, parent: '' } : d));
  }

  function patch(id, changes) {
    devices = devices.map((d) => (d.id === id ? { ...d, ...changes } : d));
  }

  // Porta usada de um switch?
  function portUsed(switchId, port) {
    return devices.some((d) => d.parent === switchId && d.port === port);
  }

  // Ponto de saída do cabo: a porta do switch, quando o aparelho tem porta; senão a base do nó.
  function portStart(parentNode, port, a) {
    if (parentNode?.kind === 'switch' && port) {
      const idx = port - 1;
      return { x: a.x + 12 + (idx % 12) * PORT_STEP + 6, y: a.y + NODE_H + 2 + Math.floor(idx / 12) * PORT_ROW_H + 12 };
    }
    return { x: a.x + NODE_W / 2, y: a.y + (parentNode?.height ?? NODE_H) };
  }

  // Posição do ponteiro dentro do mapa (já descontando a escala da tela).
  function svgPoint(e) {
    const pt = new DOMPoint(e.clientX, e.clientY);
    return pt.matrixTransform(svgEl.getScreenCTM().inverse());
  }

  function startDrag(e, n) {
    if (e.button !== 0) return;
    const p = svgPoint(e);
    drag = { id: n.id, dx: p.x - pos[n.id].x, dy: p.y - pos[n.id].y, moved: false };
  }

  function startLink(e, n) {
    e.stopPropagation();
    linkFrom = n.id;
    linkPos = svgPoint(e);
  }

  function moveDrag(e) {
    if (linkFrom) {
      linkPos = svgPoint(e);
      return;
    }
    if (!drag) return;
    const p = svgPoint(e);
    drag.moved = true;
    livePos = { ...livePos, [drag.id]: { x: Math.max(0, p.x - drag.dx), y: Math.max(0, p.y - drag.dy) } };
  }

  // Ao soltar, a posição vai para a lista; salvar é um passo à parte.
  function endDrag(e) {
    if (linkFrom) {
      const target = document.elementFromPoint(e.clientX, e.clientY)?.closest?.('[data-id]')?.dataset?.id;
      if (target && target !== linkFrom && candidates(linkFrom).some((c) => c.id === target)) {
        patch(linkFrom, { parent: target });
      }
      linkFrom = '';
      linkPos = null;
      return;
    }
    if (!drag) return;
    if (drag.moved) {
      const q = livePos[drag.id];
      patch(drag.id, { x: Math.round(q.x), y: Math.round(q.y) });
    }
    livePos = {};
    drag = null;
  }

  // Volta todos os aparelhos para a posição automática (em árvore).
  function autoLayout() {
    devices = devices.map((d) => ({ ...d, x: null, y: null }));
    livePos = {};
  }

  // Baixa o mapa como SVG, com cores fixas para abrir fora do painel.
  function exportSvg() {
    if (!svgEl) return;
    const clone = svgEl.cloneNode(true);
    clone.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
    const style = document.createElementNS('http://www.w3.org/2000/svg', 'style');
    style.textContent = `
      text { font-family: sans-serif; }
      .title { font-size: 14px; font-weight: 600; fill: #e5e7eb; }
      .sub, .speed, .port { font-size: 11px; fill: #9ca3af; }
      .chip-text { font-size: 10px; fill: #e5e7eb; }
      .node rect { fill: #111827; stroke: #374151; stroke-width: 1.5; }
      .chip { fill: #1f2937; stroke: #374151; }
      .link { fill: none; stroke: #6b7280; stroke-width: 1.5; }
      .link.trunk { stroke-dasharray: 6 4; }`;
    clone.prepend(style);
    const blob = new Blob([new XMLSerializer().serializeToString(clone)], { type: 'image/svg+xml' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = 'network-map.svg';
    a.click();
    URL.revokeObjectURL(a.href);
  }

  async function save() {
    busy = true;
    try {
      const data = await apiPost('/api/network/diagram', { devices }, 'PUT');
      devices = data.devices;
      saved = JSON.stringify(devices);
      onInfo($t('net.saved'));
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

<svelte:window on:pointermove={moveDrag} on:pointerup={endDrag} />

<section class="card vl-glass" aria-labelledby="network-title">
  <div class="head">
    <div>
      <h2 id="network-title">{$t('net.title')}</h2>
      <p>{$t('net.help')}</p>
    </div>
    <button type="button" class="vl-btn vl-btn-primary" disabled={busy || !dirty} on:click={save}>{$t('net.save')}</button>
  </div>

  <form class="draft" on:submit|preventDefault={add}>
    <label>{$t('net.name')} <input bind:value={draft.name} maxlength="40" placeholder={$t('net.exName')} /></label>
    <label>{$t('net.type')}
      <select bind:value={draft.kind}>
        {#each Object.entries(kinds) as [value]}<option {value}>{kindLabel(value)}</option>{/each}
      </select>
    </label>
    <label>{$t('net.ipOpt')} <input bind:value={draft.ip} placeholder="192.168.0.1" inputmode="decimal" /></label>
    <label>{$t('net.dependsOn')}
      <select bind:value={draft.parent}>
        <option value="">{$t('net.nobody')}</option>
        {#each devices as d (d.id)}<option value={d.id}>{d.name}</option>{/each}
      </select>
    </label>
    <label>{$t('net.groupOpt')} <input bind:value={draft.group} maxlength="20" list="network-groups" placeholder={$t('net.exGroup')} /></label>
    <label>{$t('cfg.net.cableSpeed')}
      <select bind:value={draft.speed}>
        <option value="">{$t('net.notSet')}</option>
        {#each SPEEDS as s}<option value={s}>{s}</option>{/each}
      </select>
    </label>
    <label>{$t('net.switchPort')} {$t('cfg.net.optional')}
      <input type="number" min="1" max="96" bind:value={draft.port} placeholder={$t('net.exPort')} />
    </label>
    <label class="check"><input type="checkbox" bind:checked={draft.trunk} /> {$t('net.trunk')}</label>
    <label class="note">{$t('net.noteOpt')} <input bind:value={draft.note} maxlength="120" /></label>
    <button type="submit" class="vl-btn"><Plus size={15} /> {$t('common.add')}</button>
  </form>
  <datalist id="network-groups">{#each groups as g}<option value={g}></option>{/each}</datalist>

  {#if devices.length}
    <ul class="devices">
      {#each devices as d (d.id)}
        <li>
          <span class="name">{d.name}</span>
          <span class="kind">{kindLabel(d.kind)}{d.group ? ` · ${d.group}` : ''}{d.ip ? ` · ${ipText(d.ip)}` : ''}</span>
          <label class="pick">{$t('net.dependsOn')} {d.name}
            <select value={d.parent} on:change={(e) => patch(d.id, { parent: e.currentTarget.value })}>
              <option value="">{$t('net.nobody')}</option>
              {#each candidates(d.id) as p (p.id)}<option value={p.id}>{p.name}</option>{/each}
            </select>
          </label>
          <button type="button" class="vl-btn icon" aria-label={$t('cfg.net.removeDevice').replace('{name}', d.name)} on:click={() => remove(d.id)}><Trash2 size={14} /></button>
        </li>
      {/each}
    </ul>
  {:else}
    <p class="hint">{$t('net.none')}</p>
  {/if}

  {#if devices.length}
    <div class="views" role="tablist" aria-label={$t('net.view')}>
      <button type="button" role="tab" aria-selected={view === 'mapa'} class:active={view === 'mapa'} on:click={() => (view = 'mapa')}>{$t('net.map')}</button>
      <button type="button" role="tab" aria-selected={view === 'inventario'} class:active={view === 'inventario'} on:click={() => (view = 'inventario')}>{$t('net.inventory')}</button>
    </div>

    {#if view === 'inventario'}
      {#if dupIps.size}<p class="warn" role="alert">{$t('cfg.net.dupIp').replace('{ips}', [...dupIps].join(', '))}</p>{/if}
      <table class="inventory">
        <thead><tr><th>{$t('net.name')}</th><th>{$t('net.type')}</th><th>{$t('net.ip')}</th><th>{$t('net.group')}</th><th>{$t('net.dependsOn')}</th><th>{$t('net.cable')}</th><th>{$t('net.port')}</th></tr></thead>
        <tbody>
          {#each devices as d (d.id)}
            <tr class:dup={d.ip && dupIps.has(d.ip)}>
              <td>{d.name}</td>
              <td>{kindLabel(d.kind)}</td>
              <td>{d.ip ? ipText(d.ip) : '—'}</td>
              <td>{d.group || '—'}</td>
              <td>{d.parent ? nameOf[d.parent] ?? '—' : $t('net.nobody')}</td>
              <td>{d.speed || '—'}</td>
              <td>{d.port ?? '—'}{d.trunk ? $t('cfg.net.trunkShort') : ''}</td>
            </tr>
          {/each}
        </tbody>
      </table>
    {:else}
    <div class="diagram" role="img" aria-label={$t('cfg.net.diagramAria').replace('{count}', devices.length)}>
      <svg bind:this={svgEl} viewBox="0 0 {extentX} {extentY}" width={extentX} height={extentY}>
        {#each layout.edges as e (e.from + e.to)}
          {@const a = pos[e.from]}
          {@const b = pos[e.to]}
          {@const parentNode = layout.nodes.find((n) => n.id === e.from)}
          {@const start = portStart(parentNode, e.port, a)}
          {#if a && b}
            <path
              d="M {start.x} {start.y} V {(start.y + b.y) / 2} H {b.x + NODE_W / 2} V {b.y}"
              class="link"
              class:trunk={e.trunk}
              style="stroke: {colorOf(e.group)}; stroke-width: {widthOf(e.speed)}"
            />
            {#if e.port}
              <text class="port" x={b.x + NODE_W / 2 + 6} y={b.y - 6}>{$t('cfg.net.portLabel').replace('{port}', e.port)}</text>
            {/if}
            {#if e.speed}
              <text class="speed" x={(a.x + b.x) / 2 + NODE_W / 2 + 6} y={(a.y + parentNode.height + b.y) / 2 - 4}>{e.speed}</text>
            {/if}
          {/if}
        {/each}
        {#if linkFrom && pos[linkFrom] && linkPos}
          {@const from = layout.nodes.find((n) => n.id === linkFrom)}
          <line class="link-preview" x1={pos[linkFrom].x + NODE_W / 2} y1={pos[linkFrom].y + (from?.height ?? NODE_H)} x2={linkPos.x} y2={linkPos.y} />
        {/if}
        {#each layout.nodes as n (n.id)}
          <g transform="translate({pos[n.id].x} {pos[n.id].y})" class="node kind-{n.kind}" class:selected={selected === n.id} role="button" tabindex="0" aria-label={$t('cfg.net.viewDevice').replace('{name}', n.name)} data-id={n.id} on:pointerdown={(e) => startDrag(e, n)} on:click={() => (selected = n.id)} on:keydown={(e) => e.key === 'Enter' && (selected = n.id)}>
            <rect width={NODE_W} height={n.height} rx="10" style="stroke: {colorOf(n.group)}" />
            <circle class="handle" cx={NODE_W / 2} cy={n.height} r="6" role="button" tabindex="-1" aria-label={$t('cfg.net.linkDevice').replace('{name}', n.name)} on:pointerdown={(e) => startLink(e, n)} />
            <text x="12" y="26" class="title">{short(n.name)}</text>
            <text x="12" y="46" class="sub">{kindLabel(n.kind)}{n.ip ? ` · ${ipText(n.ip)}` : ''}</text>
            {#if n.ports}
              {#each Array.from({ length: n.ports }, (_, k) => k + 1) as p (p)}
                <g transform="translate({12 + ((p - 1) % 12) * PORT_STEP} {NODE_H + 2 + Math.floor((p - 1) / 12) * PORT_ROW_H})">
                  <rect width="12" height="12" rx="2" class="port-box" class:used={portUsed(n.id, p)} />
                  <text x="6" y="9" class="port-num">{p}</text>
                </g>
              {/each}
            {/if}
            {#each n.inside as item, i (item.id)}
              <g transform="translate({12 + (i % 2) * 86} {NODE_H + 4 + Math.floor(i / 2) * 18})">
                <rect width="82" height="15" rx="4" class="chip kind-{item.kind}" />
                <text x="5" y="11" class="chip-text">{short(item.name, 11)}</text>
              </g>
            {/each}
          </g>
        {/each}
      </svg>
    </div>

    <div class="tools">
      <label class="check"><input type="checkbox" bind:checked={showIps} /> {$t('net.showIps')}</label>
      <button type="button" class="vl-btn" on:click={autoLayout}>{$t('net.autoArrange')}</button>
      <button type="button" class="vl-btn" on:click={exportSvg}>{$t('net.downloadSvg')}</button>
      {#if !showIps}<span class="hint">{$t('net.hiddenIpsNote')}</span>{/if}
    </div>

    <div class="legend" aria-label={$t('net.legend')}>
      {#each usedKinds as k (k)}<span class="kind-{k}"><i></i>{kindLabel(k)}</span>{/each}
      {#each groups as g (g)}<span><i style="border-color: {colorOf(g)}"></i>{g}</span>{/each}
      {#each SPEEDS.filter((s) => devices.some((d) => d.speed === s)) as s (s)}<span><b class="line" style="height: {widthOf(s)}px"></b>{s}</span>{/each}
    </div>

    {/if}
    {#if picked && view === 'mapa'}
      <dl class="detail" aria-live="polite">
        <div><dt>{$t('net.name')}</dt><dd>{picked.name}</dd></div>
        <div><dt>{$t('net.type')}</dt><dd>{kindLabel(picked.kind)}</dd></div>
        <div><dt>{$t('net.ip')}</dt><dd>{picked.ip ? ipText(picked.ip) : '—'}</dd></div>
        <div><dt>{$t('net.dependsOn')}</dt><dd>{picked.parent ? nameOf[picked.parent] ?? '—' : $t('net.nobody')}</dd></div>
        <div><dt>{$t('net.group')}</dt><dd>{picked.group || '—'}</dd></div>
        <div><dt>{$t('net.cable')}</dt><dd>{picked.speed || '—'}</dd></div>
        <div><dt>{$t('net.switchPort')}</dt><dd>{picked.port ?? '—'}{picked.trunk ? $t('cfg.net.trunkShort') : ''}</dd></div>
        {#if picked.note}<div><dt>{$t('net.note')}</dt><dd>{picked.note}</dd></div>{/if}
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
  .tools { display: flex; flex-wrap: wrap; gap: 12px; align-items: center; font-size: 13px; }
  .tools .check { flex-direction: row; align-items: center; gap: 6px; }
  .tools .hint { margin: 0; font-size: 12px; color: var(--vl-text-muted); }
  .views { display: flex; gap: 6px; }
  .views button { font: inherit; font-size: 13px; padding: 5px 12px; border-radius: 8px; border: 1px solid var(--vl-border); background: none; color: var(--vl-text-muted); cursor: pointer; }
  .views button.active { background: var(--vl-accent-soft); color: var(--vl-accent-text); font-weight: 600; }
  .warn { margin: 0; font-size: 13px; color: var(--vl-red); }
  .inventory { width: 100%; border-collapse: collapse; font-size: 13px; }
  .inventory th, .inventory td { text-align: left; padding: 6px 8px; border-bottom: 1px solid var(--vl-border); }
  .inventory th { color: var(--vl-text-muted); font-weight: 600; font-size: 12px; }
  .inventory tr.dup td { color: var(--vl-red); font-weight: 600; }
  svg { display: block; max-width: 100%; height: auto; }
  .link { fill: none; stroke: var(--vl-text-muted); stroke-width: 1.5; }
  .speed { font-size: 10px; fill: var(--vl-text-muted); }
  .port { font-size: 10px; fill: var(--vl-text); font-weight: 600; }
  .port-box { fill: var(--vl-surface-hover); stroke: var(--vl-border); }
  .port-box.used { fill: var(--vl-accent-soft); stroke: var(--vl-accent); }
  .port-num { font-size: 8px; fill: var(--vl-text-muted); text-anchor: middle; }
  .link.trunk { stroke-dasharray: 6 4; }
  .check { flex-direction: row !important; align-items: center; gap: 6px !important; }
  .node rect { fill: var(--vl-surface); stroke: var(--vl-border); stroke-width: 1.5; }
  .node { cursor: grab; touch-action: none; }
  .handle { fill: var(--vl-accent); stroke: var(--vl-surface); stroke-width: 2; cursor: crosshair; }
  .link-preview { stroke: var(--vl-accent); stroke-width: 2; stroke-dasharray: 4 3; pointer-events: none; }
  .node:active { cursor: grabbing; }
  .node:focus-visible rect { outline: 2px solid var(--vl-accent); }
  .node.selected rect { stroke-width: 2.5; }
  .node .title { font-size: 14px; font-weight: 600; fill: var(--vl-text); }
  .node .sub { font-size: 11px; fill: var(--vl-text-muted); }
  .node.kind-internet rect, .node.kind-modem rect { stroke: var(--vl-accent); }
  .node.kind-server rect { fill: var(--vl-accent-soft); }
  .chip { fill: var(--vl-surface-hover); stroke: var(--vl-border); }
  .chip-text { font-size: 10px; fill: var(--vl-text); }
  .legend { display: flex; flex-wrap: wrap; gap: 12px; font-size: 12px; color: var(--vl-text-muted); align-items: center; }
  .legend span { display: inline-flex; align-items: center; gap: 6px; }
  .legend i { width: 10px; height: 10px; border-radius: 3px; border: 1.5px solid var(--vl-border); background: var(--vl-surface); }
  .legend .kind-internet i, .legend .kind-modem i { border-color: var(--vl-accent); }
  .legend .line { display: inline-block; width: 24px; background: var(--vl-text-muted); border-radius: 2px; }
  .detail { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 10px; margin: 0; font-size: 13px; }
  .detail dt { font-size: 12px; color: var(--vl-text-muted); }
  .detail dd { margin: 2px 0 0; }
  @media (max-width: 700px) {
    .devices li { grid-template-columns: minmax(0, 1fr) auto; }
    .devices .kind, .devices .pick { grid-column: 1 / -1; }
  }
</style>
