<script>
  // Linha da média com a faixa entre o mínimo e o pico. Um eixo só; séries: [{ name, color, points, ...resumo }].
  import { formatWhen } from '../../lib/versions.js';
  import { t, locale } from '../../lib/i18n.js';
  import { nearest, niceScale, segments, timeTicks } from '../../lib/charts.js';

  export let title;
  export let series;
  export let start;
  export let end;
  export let step;
  export let format = String;
  export let top = null; // teto fixo do eixo, como 100 em porcentagem
  export let base = 10;
  export let band = true;
  export let note = '';

  const H = 170;
  const PAD = { top: 10, right: 8, bottom: 24, left: base === 1024 ? 70 : 52 };
  let width = 0;
  let at = null; // instante em destaque

  $: shown = series.filter((s) => s?.points?.length);
  $: peak = Math.max(0, ...shown.map((s) => (band ? s.max : Math.max(...s.points.map((p) => p[1])))));
  $: scale = niceScale(top ?? peak, 4, base);
  $: plotW = Math.max(width - PAD.left - PAD.right, 1);
  $: x = (t) => PAD.left + ((t - start) / (end - start)) * plotW;
  $: y = (v) => PAD.top + (1 - Math.min(v, scale.top) / scale.top) * (H - PAD.top - PAD.bottom);
  $: paths = shown.map((s) => segments(s.points, step).map((pts) => ({
    line: pts.map((p, i) => `${i ? 'L' : 'M'}${x(p[0]).toFixed(1)} ${y(p[1]).toFixed(1)}`).join(''),
    area: `${pts.map((p, i) => `${i ? 'L' : 'M'}${x(p[0]).toFixed(1)} ${y(p[3]).toFixed(1)}`).join('')}${[...pts].reverse().map((p) => `L${x(p[0]).toFixed(1)} ${y(p[2]).toFixed(1)}`).join('')}Z`,
    alone: pts.length === 1 ? pts[0] : null,
  })));
  $: marks = at === null ? [] : shown.map((s) => ({ s, p: nearest(s.points, at, step) })).filter((m) => m.p);
  $: when = marks[0]?.p[0];
  $: summary = shown.map((s) => $t('hi.summary').replace('{name}', s.name).replace('{avg}', format(s.avg)).replace('{max}', format(s.max))).join('; ');

  function move(e) {
    const box = e.currentTarget.getBoundingClientRect();
    at = start + ((e.clientX - box.left - PAD.left) / plotW) * (end - start);
  }
  // Teclado: as setas andam um ponto por vez.
  function key(e) {
    if (e.key === 'Escape') { at = null; return; }
    const dir = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
    if (!dir || !shown.length) return;
    e.preventDefault();
    const pts = shown[0].points;
    const i = when === undefined ? pts.length : pts.findIndex((p) => p[0] === when);
    at = pts[Math.min(Math.max(i + dir, 0), pts.length - 1)][0];
  }
</script>

<section class="chart vl-glass">
  <div class="head">
    <h3>{title}</h3>
    {#if shown.length > 1}
      <div class="legend">{#each shown as s}<span><i style="background: {s.color}"></i>{s.name}</span>{/each}</div>
    {/if}
  </div>

  {#if shown.length}
    <div class="stats"><slot /></div>
    <!-- svelte-ignore a11y-no-noninteractive-tabindex a11y-no-noninteractive-element-interactions -->
    <div class="plot" bind:clientWidth={width} role="img" aria-label="{title}. {summary}" tabindex="0"
      on:pointermove={move} on:pointerdown={move} on:pointerleave={() => (at = null)} on:blur={() => (at = null)} on:keydown={key}>
      {#if width}
        <svg {width} height={H} aria-hidden="true">
          {#each scale.ticks as v}
            <line class="grid" x1={PAD.left} x2={width - PAD.right} y1={y(v)} y2={y(v)} />
            <text class="tick" x={PAD.left - 8} y={y(v) + 4} text-anchor="end">{format(v)}</text>
          {/each}
          {#each timeTicks(start, end) as tick}
            {#if x(tick.t) > PAD.left + 10 && x(tick.t) < width - 18}<text class="tick" x={x(tick.t)} y={H - 6} text-anchor="middle">{tick.label}</text>{/if}
          {/each}
          {#each paths as parts, i}
            {#each parts as part}
              {#if band}<path d={part.area} fill={shown[i].color} opacity="0.16" />{/if}
              {#if part.alone}<circle cx={x(part.alone[0])} cy={y(part.alone[1])} r="3" fill={shown[i].color} />
              {:else}<path class="line" d={part.line} stroke={shown[i].color} />{/if}
            {/each}
          {/each}
          {#if marks.length}
            <line class="cross" x1={x(when)} x2={x(when)} y1={PAD.top} y2={H - PAD.bottom} />
            {#each marks as m}<circle class="dot" cx={x(m.p[0])} cy={y(m.p[1])} r="4.5" fill={m.s.color} />{/each}
          {/if}
        </svg>
        {#if marks.length}
          <div class="tip" class:left={x(when) > width / 2} style="{x(when) > width / 2 ? `right: ${width - x(when) + 10}px` : `left: ${x(when) + 10}px`}">
            <time>{formatWhen(when * 1000, undefined, false, $locale)}</time>
            {#each marks as m}
              <div><i style="background: {m.s.color}"></i><strong>{format(m.p[1])}</strong> {marks.length > 1 ? m.s.name : $t('hi.onAverage')}</div>
              {#if band}<small>{$t('hi.range').replace('{min}', format(m.p[2])).replace('{max}', format(m.p[3]))}</small>{/if}
            {/each}
          </div>
        {/if}
      {/if}
    </div>
    {#if note}<p>{note}</p>{/if}
    <details>
      <summary>{$t('hi.viewTable')}</summary>
      <div class="table">
        <table>
          <thead><tr><th>{$t('hi.when')}</th>{#each shown as s}<th>{shown.length > 1 ? s.name : $t('hi.avg')}</th>{#if band}<th>{$t('hi.min')}</th><th>{$t('hi.peakLabel')}</th>{/if}{/each}</tr></thead>
          <tbody>
            {#each [...shown[0].points].reverse() as p (p[0])}
              <tr><td>{formatWhen(p[0] * 1000, undefined, false, $locale)}</td>{#each shown as s}{@const v = s === shown[0] ? p : s.points.find((o) => o[0] === p[0])}<td>{v ? format(v[1]) : '—'}</td>{#if band}<td>{format(v[2])}</td><td>{format(v[3])}</td>{/if}{/each}</tr>
            {/each}
          </tbody>
        </table>
      </div>
    </details>
  {:else}
    <p>{note || $t('hi.noReadings')}</p>
  {/if}
</section>

<style>
  .chart { display: flex; flex-direction: column; gap: 10px; min-width: 0; padding: 16px; border-radius: var(--vl-radius-lg); }
  .head { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 6px 14px; }
  h3 { margin: 0; font-size: 14px; }
  .legend { display: flex; gap: 14px; font-size: 12px; color: var(--vl-text-muted); }
  .legend span { display: inline-flex; align-items: center; gap: 6px; }
  i { flex: none; width: 14px; height: 3px; border-radius: 2px; }
  .plot { position: relative; height: 170px; min-width: 0; border-radius: 8px; touch-action: pan-y; }
  .plot:focus-visible { outline: 2px solid var(--vl-accent); outline-offset: 3px; }
  svg { display: block; position: absolute; }
  .grid { stroke: var(--vl-border); }
  .cross { stroke: var(--vl-text-muted); }
  .tick { font-size: 11px; fill: var(--vl-text-muted); font-variant-numeric: tabular-nums; }
  .line { fill: none; stroke-width: 2; stroke-linejoin: round; stroke-linecap: round; }
  .dot { stroke: var(--vl-surface-solid); stroke-width: 2; }
  .tip { position: absolute; top: 6px; z-index: 2; display: flex; flex-direction: column; gap: 3px; padding: 8px 10px; border: 1px solid var(--vl-border-strong); border-radius: 10px; background: var(--vl-surface-solid); box-shadow: var(--vl-shadow); font-size: 12px; color: var(--vl-text-muted); white-space: nowrap; pointer-events: none; }
  .tip div { display: flex; align-items: center; gap: 6px; }
  .tip strong { font-size: 13px; color: var(--vl-text); }
  .tip small { padding-left: 20px; }
  p, summary { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
  summary { cursor: pointer; }
  .table { max-height: 240px; margin-top: 8px; overflow: auto; }
  table { width: 100%; border-collapse: collapse; font-size: 13px; font-variant-numeric: tabular-nums; }
  th, td { padding: 5px 8px; text-align: right; white-space: nowrap; border-bottom: 1px solid var(--vl-border); }
  th:first-child, td:first-child { text-align: left; }
  th { position: sticky; top: 0; background: var(--vl-surface-solid); font-weight: 600; color: var(--vl-text-muted); }
</style>
