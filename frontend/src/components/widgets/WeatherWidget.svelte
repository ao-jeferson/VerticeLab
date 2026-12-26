<script>
  import { onDestroy } from 'svelte';
  import { Droplets, MapPin, Umbrella, Wind } from 'lucide-svelte';
  import { api } from '../../lib/api.js';
  import { dayLabel, degrees, describeWeather } from '../../lib/weather.js';
  import { widgetsDialog } from '../../template/store.js';
  import Loading from '../Loading.svelte';
  import WeatherIcon from './WeatherIcon.svelte';
  export let widget;

  const EVERY = 15 * 60 * 1000;
  let data = null;
  let error = '';
  let turn = 0;

  async function load() {
    const mine = ++turn;
    try {
      const fresh = await api(`/api/widgets/${widget.id}/weather`);
      if (mine === turn) { data = fresh; error = ''; }
    } catch (e) {
      if (mine === turn) error = e.message;
    }
  }

  // Trocar de cidade recarrega; a leitura da API a cada minuto, com a mesma cidade, não.
  $: spot = `${widget.place.lat},${widget.place.lon}`;
  $: if (spot) { data = null; load(); }
  const timer = setInterval(load, EVERY);
  onDestroy(() => { turn++; clearInterval(timer); });

  $: now = data && describeWeather(data.code, data.is_day);
  $: at = data && new Date(data.at * 1000).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });
</script>

<section class="widget vl-glass" aria-label={`Tempo em ${widget.place.name}`}>
  <header>
    <button type="button" title="Trocar de cidade" on:click={() => widgetsDialog.set({ city: widget.id })}><MapPin size={14} /> <span>{widget.place.name}</span></button>
    {#if data}<small>às {at}</small>{/if}
  </header>
  {#if data}
    <div class="now">
      <WeatherIcon icon={now.icon} size={38} />
      <strong>{degrees(data.temp)}</strong>
      <div><b>{now.label}</b><small>Sensação de {degrees(data.feels_like)}</small></div>
    </div>
    <div class="extra">
      <span><Droplets size={13} /> Umidade {Math.round(data.humidity)}%</span>
      <span><Wind size={13} /> Vento {Math.round(data.wind_kmh)} km/h</span>
    </div>
    <ol>
      {#each data.days as day, i (day.date)}
        {@const sky = describeWeather(day.code)}
        <li title={sky.label}>
          <span class="day">{dayLabel(day.date, i)}</span>
          <WeatherIcon icon={sky.icon} size={18} />
          <span class="range"><b>{degrees(day.max)}</b> {degrees(day.min)}</span>
          <small aria-label={day.rain == null ? undefined : `${day.rain}% de chance de chuva`}><Umbrella size={11} /> {day.rain == null ? '—' : `${day.rain}%`}</small>
        </li>
      {/each}
    </ol>
  {:else if error}
    <p role="alert">{error}</p>
    <button type="button" class="vl-btn vl-btn-sm" on:click={load}>Tentar de novo</button>
  {:else}
    <Loading inline text="Lendo a previsão…" />
  {/if}
  <a href="https://open-meteo.com/" target="_blank" rel="noreferrer">Dados do tempo: Open-Meteo.com</a>
</section>

<style>
  .widget { display: flex; flex-direction: column; align-items: stretch; gap: 12px; min-width: 0; padding: 16px; border-radius: 14px; }
  .widget > .vl-btn { align-self: flex-start; }
  header { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
  header button { display: inline-flex; align-items: center; gap: 6px; min-width: 0; padding: 0; border: 0; background: none; color: inherit; font: inherit; font-size: 14px; font-weight: 600; cursor: pointer; }
  header span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  header button:hover span { text-decoration: underline; }
  small { flex: none; font-size: 12px; color: var(--vl-text-muted); }
  .now { display: flex; align-items: center; gap: 12px; }
  .now strong { font-size: 34px; line-height: 1; font-variant-numeric: tabular-nums; }
  .now div { display: flex; flex-direction: column; gap: 2px; min-width: 0; font-size: 13.5px; }
  .now b { font-weight: 600; }
  .extra { display: flex; flex-wrap: wrap; gap: 4px 14px; font-size: 12px; color: var(--vl-text-muted); }
  .extra span { display: inline-flex; align-items: center; gap: 5px; }
  ol { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 6px; margin: 0; padding: 10px 0 0; border-top: 1px solid var(--vl-border); list-style: none; }
  li { display: flex; flex-direction: column; align-items: center; gap: 4px; font-size: 12.5px; }
  li small { display: inline-flex; align-items: center; gap: 3px; }
  .day { color: var(--vl-text-muted); }
  .range { color: var(--vl-text-muted); white-space: nowrap; font-variant-numeric: tabular-nums; }
  .range b { color: var(--vl-text); }
  p { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
  a { margin-top: auto; font-size: 11px; color: var(--vl-text-muted); }
  :global(.mobile-shell) header button { min-height: 32px; }
</style>
