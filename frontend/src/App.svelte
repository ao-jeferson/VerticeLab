<script>
  import { onMount } from 'svelte';

  let tab = 'deck';
  let containers = [];
  let catalog = [];
  let search = '';
  let domain = 'cerbero.top';
  let sys = { mem_used_gb: 0, mem_total_gb: 0, cpu_cores: 0 };

  async function loadAll() {
    const [cRes, sRes, catRes] = await Promise.all([
      fetch('/api/containers'),
      fetch('/api/system'),
      fetch(`/api/catalog?q=${encodeURIComponent(search)}&per_page=24`)
    ]);
    containers = (await cRes.json()).containers || [];
    sys = await sRes.json();
    const catData = await catRes.json();
    catalog = catData.apps || [];
    domain = catData.domain || domain;
  }

  onMount(loadAll);
</script>

<header class="border-b border-zinc-800/80 bg-zinc-950/80 backdrop-blur-md sticky top-0 z-20">
  <div class="max-w-6xl mx-auto px-4 sm:px-6 py-3 flex items-center justify-between">
    <div>
      <h1 class="text-lg sm:text-xl font-bold tracking-tight text-indigo-400">
        VerticeLab <span class="text-xs font-normal text-zinc-500">v4.0 (Rust + Svelte)</span>
      </h1>
    </div>
    <nav class="flex gap-1 text-sm">
      <button on:click={() => tab = 'deck'} class="px-3 py-1.5 rounded-lg {tab === 'deck' ? 'bg-indigo-500/15 text-indigo-300' : 'text-zinc-400 hover:bg-zinc-900'}">🏠 Dashboard</button>
      <button on:click={() => tab = 'store'} class="px-3 py-1.5 rounded-lg {tab === 'store' ? 'bg-indigo-500/15 text-indigo-300' : 'text-zinc-400 hover:bg-zinc-900'}">🛒 Loja</button>
    </nav>
  </div>
</header>

<main class="max-w-6xl mx-auto px-4 sm:px-6 py-6 space-y-6">
  {#if tab === 'deck'}
    <section class="grid grid-cols-2 gap-4">
      <div class="p-4 rounded-xl bg-zinc-900/70 border border-zinc-800">
        <div class="text-xs text-zinc-400">Memória RAM</div>
        <div class="text-2xl font-bold text-emerald-400 mt-1">{sys.mem_used_gb} / {sys.mem_total_gb} GB</div>
      </div>
      <div class="p-4 rounded-xl bg-zinc-900/70 border border-zinc-800">
        <div class="text-xs text-zinc-400">CPU Cores</div>
        <div class="text-2xl font-bold text-indigo-400 mt-1">{sys.cpu_cores} cores</div>
      </div>
    </section>

    <section>
      <h2 class="text-base font-semibold mb-3">Containers em Execução ({containers.length})</h2>
      <div class="grid grid-cols-2 sm:grid-cols-4 md:grid-cols-5 gap-3">
        {#each containers.slice(0, 25) as c}
          <div class="aspect-square p-3 rounded-2xl bg-zinc-900/80 border border-zinc-800 flex flex-col justify-between">
            <div class="w-9 h-9 rounded-xl bg-zinc-800 flex items-center justify-center font-bold text-indigo-400 text-sm">
              {c.name.charAt(0).toUpperCase()}
            </div>
            <div class="min-w-0">
              <div class="font-medium text-xs truncate">{c.name}</div>
              <div class="text-[11px] {c.status === 'running' ? 'text-emerald-400' : 'text-zinc-500'}">{c.status}</div>
            </div>
          </div>
        {/each}
      </div>
    </section>
  {:else}
    <section class="space-y-4">
      <div class="flex justify-between items-center">
        <h2 class="text-lg font-semibold">Loja GitOps</h2>
        <input bind:value={search} on:input={loadAll} placeholder="Buscar..." class="px-3 py-1.5 rounded-lg bg-zinc-900 border border-zinc-700 text-sm" />
      </div>
      <div class="grid grid-cols-1 sm:grid-cols-3 gap-4">
        {#each catalog as app}
          <div class="p-4 rounded-xl bg-zinc-900/70 border border-zinc-800 flex flex-col justify-between gap-3">
            <div class="flex items-center gap-3">
              <img src={app.icon} alt={app.name} class="w-9 h-9 rounded bg-zinc-800 p-1 object-contain" />
              <div class="truncate">
                <div class="font-semibold truncate">{app.name}</div>
                <div class="text-xs text-indigo-400">{app.category}</div>
              </div>
            </div>
          </div>
        {/each}
      </div>
    </section>
  {/if}
</main>
