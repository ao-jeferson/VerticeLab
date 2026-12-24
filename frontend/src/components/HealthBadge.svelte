<script>export let state='unknown'; export let label='';
$: map={running:['Online','ok'],healthy:['Saudável','ok'],ok:['Saudável','ok'],attention:['Atenção','warn'],warning:['Atenção','warn'],created:['Criado, não iniciado','warn'],paused:['Pausado','warn'],restarting:['Reiniciando','warn'],exited:['Parado','bad'],dead:['Falhou','bad'],failed:['Falhou','bad'],unknown:['Desconhecido','muted']};
$: [text,kind]=map[state]||[label||state,'muted'];
</script>
<span class="badge {kind}"><span aria-hidden="true">{kind==='ok'?'●':kind==='warn'?'▲':kind==='bad'?'■':'○'}</span> {label||text}</span>
<style>.badge{display:inline-flex;gap:.35rem;align-items:center;font-size:.76rem;font-weight:700;padding:.2rem .6rem;border:1px solid var(--vl-border);border-radius:999px;color:var(--vl-text);background:color-mix(in srgb,var(--vl-surface-muted) 80%,transparent);white-space:nowrap}.ok{color:var(--vl-success)}.warn{color:var(--vl-warning)}.bad{color:var(--vl-danger)}.muted{color:var(--vl-text-muted)}</style>
