
<script>export let state='unknown'; export let label='';
$: map={running:['Saudável','ok'],healthy:['Saudável','ok'],ok:['Saudável','ok'],attention:['Atenção','warn'],warning:['Atenção','warn'],exited:['Parado','bad'],failed:['Falhou','bad'],unknown:['Desconhecido','muted']};
$: [text,kind]=map[state]||[label||state,'muted'];
</script>
<span class="badge {kind}"><span aria-hidden="true">{kind==='ok'?'●':kind==='warn'?'▲':kind==='bad'?'■':'○'}</span> {label||text}</span>
<style>.badge{display:inline-flex;gap:.35rem;align-items:center;font-size:.78rem;padding:.18rem .55rem;border:1px solid var(--vl-border);border-radius:999px;color:var(--vl-text)}.ok{color:var(--vl-success)}.warn{color:var(--vl-warning)}.bad{color:var(--vl-danger)}.muted{color:var(--vl-text-muted)}</style>
