<script>
  import AlertLog from '../../components/history/AlertLog.svelte';
  import ActivityLog from '../../components/history/ActivityLog.svelte';
</script>

<section class="page">
  <div>
    <h1>Histórico</h1>
    <p>O que aconteceu no servidor e no painel.</p>
  </div>
  <AlertLog />
  <ActivityLog />
</section>

<style>
  .page { display: flex; flex-direction: column; gap: 16px; }
  h1 { margin: 0; font-size: 22px; }
  p { margin: 3px 0 0; font-size: 12.5px; color: var(--vl-text-muted); }
</style>
