<script>
  import AppsUsage from '../../components/history/AppsUsage.svelte';
  import { t } from '../../lib/i18n.js';
  import ActivityLog from '../../components/history/ActivityLog.svelte';
  import AlertLog from '../../components/history/AlertLog.svelte';
  import HostCharts from '../../components/history/HostCharts.svelte';
  import RangeToggle from '../../components/history/RangeToggle.svelte';

  let period = '24h';
</script>

<section class="page">
  <div>
    <h1>{$t('hi.title')}</h1>
    <p>{$t('hi.subtitle')}</p>
  </div>
  <div class="head">
    <h2>{$t('hi.serverUsage')}</h2>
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
  h1 { margin: 0; font-size: 24px; }
  p { margin: 3px 0 0; font-size: 13px; color: var(--vl-text-muted); }
</style>
