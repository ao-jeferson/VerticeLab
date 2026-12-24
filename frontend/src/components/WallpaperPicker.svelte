
<script>
  export let wallpaper; export let blur; export let overlay; export let opacity;
  const presets=[['nenhum','Limpo',''],['carro','Carro genérico','/wallpapers/carro-generico.svg'],['estrada','Estrada','/wallpapers/estrada-generica.svg'],['ceu','Céu','/wallpapers/ceu-generico.svg'],['noite','Noite','/wallpapers/noite-generica.svg']];
  function upload(e){const f=e.target.files[0]; if(!f) return; if(f.size>1500000){alert('Imagem maior que 1,5 MB. Escolha uma menor para guardar neste dispositivo.');return;} const r=new FileReader(); r.onload=()=>{wallpaper=r.result;}; r.readAsDataURL(f);}
</script>
<section class="panel" aria-label="Papel de parede">
  <h3>Papel de parede</h3>
  <div class="presets">
    {#each presets as [id,label,url]}
      <button class:active={wallpaper===url} on:click={()=>wallpaper=url}>
        {#if url}<img src={url} alt=""/>{:else}<span class="clean"></span>{/if}<span>{label}</span>
      </button>
    {/each}
  </div>
  <label class="upload">Enviar imagem própria (fica só neste dispositivo)
    <input type="file" accept="image/*" on:change={upload}/>
  </label>
  <label>Desfoque <input type="range" min="0" max="32" bind:value={blur}/><output>{blur}px</output></label>
  <label>Escurecer/clarear <input type="range" min="0" max="0.7" step="0.01" bind:value={overlay}/><output>{Math.round(overlay*100)}%</output></label>
  <label>Transparência dos cartões <input type="range" min="0.55" max="1" step="0.01" bind:value={opacity}/><output>{Math.round(opacity*100)}%</output></label>
</section>
<style>
.panel{display:grid;gap:.8rem}.presets{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:.7rem}
button{display:grid;gap:.4rem;padding:.5rem;border:1px solid var(--vl-border);border-radius:var(--vl-radius-control);background:var(--vl-surface);color:var(--vl-text);cursor:pointer;text-align:left}
button.active{outline:2px solid var(--vl-accent)}img,.clean{width:100%;height:64px;object-fit:cover;border-radius:8px;background:var(--vl-surface-muted)}
label{display:grid;grid-template-columns:1fr auto;gap:.4rem;align-items:center;color:var(--vl-text-muted)}label input[type=range]{grid-column:1/-1;width:100%}.upload input{grid-column:1/-1}
</style>
