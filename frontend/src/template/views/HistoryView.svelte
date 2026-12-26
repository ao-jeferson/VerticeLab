<script>
  import AppsUsage from '../../components/history/AppsUsage.svelte';
  import ActivityLog from '../../components/history/ActivityLog.svelte';
  import AlertLog from '../../components/history/AlertLog.svelte';
  import HostCharts from '../../components/history/HostCharts.svelte';
  import RangeToggle from '../../components/history/RangeToggle.svelte';

  let period = '24h';
</script>

<section class="page">
  <div>
    <h1>Histórico</h1>
    <p>Uso do servidor, alertas e o que foi feito no painel.</p>
  </div>
  <div class="head">
    <h2>Uso do servidor</h2>
    <RangeToggle bind:value={period} />
  </div>
  <HostCharts {period} />
  <AppsUsage {period} />
  <AlertLog />
  <ActivityLog />
</section>

<style>
  .page { display: flex; flex-direction: column; gap: 16px; }
  .head { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 12px; }
  h2 { margin: 0; font-size: 16px; }
  h1 { margin: 0; font-size: 22px; }
  p { margin: 3px 0 0; font-size: 12.5px; color: var(--vl-text-muted); }
</style>
