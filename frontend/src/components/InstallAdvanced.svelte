<script>
  // Opções avançadas da instalação, fechadas por padrão. As regras e os limites estão em app/app_options.py.
  import { onMount } from 'svelte';
  import InstallRows from './InstallRows.svelte';
  import { CAPABILITIES } from '../lib/store-install.js';
  import { api } from '../lib/api.js';
  export let options; // form.options, vinculado com bind:
  export let port;
  export let hasDomain = false;
  export let needsSocket = false; // o catálogo marca o app que precisa do socket do Docker

  // Redes Docker que já existem neste servidor. A proxy (do Traefik) é o padrão e não se repete na lista.
  let networks = [], networkError = '';
  onMount(async () => {
    try { networks = (await api('/api/host/networks')).networks.filter((n) => n !== 'proxy'); }
    catch { networkError = 'Não foi possível listar as redes do servidor.'; }
  });
  const dockerSocket = (path) => /(^|\/)docker\.sock$/.test(path || '');
</script>

<details>
  <summary>Opções avançadas <span>portas, pastas do servidor, recursos, comando e permissões</span></summary>
  <div class="body">
    {#if options.network !== 'host'}
      <InstallRows title="Portas adicionais" hint="Só para apps que usam mais de uma porta, como DNS ou torrent." add="Incluir porta" blank={{ host: '', container: '', protocol: 'tcp' }} bind:rows={options.ports} let:i>
        <input class="vl-input" type="number" min="1" max="65535" placeholder="No servidor" aria-label="Porta no servidor" bind:value={options.ports[i].host} />
        <input class="vl-input" type="number" min="1" max="65535" placeholder="No container" aria-label="Porta no container" bind:value={options.ports[i].container} />
        <select class="vl-select" aria-label="Protocolo" bind:value={options.ports[i].protocol}><option value="tcp">TCP</option><option value="udp">UDP</option></select>
      </InstallRows>
    {/if}

    <div class="fields">
      <label>Reinício
        <select class="vl-select" bind:value={options.restart}>
          <option value="unless-stopped">Sempre, menos se eu parar</option>
          <option value="always">Sempre</option>
          <option value="on-failure">Só depois de falha</option>
          <option value="no">Nunca</option>
        </select>
      </label>
      <label>Limite de memória (MB)<input class="vl-input" type="number" min="16" placeholder="Sem limite" bind:value={options.memory_mb} /></label>
      <label>Prioridade de CPU
        <select class="vl-select" bind:value={options.cpu}>
          <option value="low">Baixa</option>
          <option value="normal">Normal</option>
          <option value="high">Alta</option>
        </select>
      </label>
    </div>
    <label>Comando do container<input class="vl-input code" placeholder="Padrão da imagem" autocapitalize="none" spellcheck="false" bind:value={options.command} /></label>

    <div class="danger">
      <h3>Acesso ao servidor</h3>
      <p>Estas opções tiram parte da proteção do container. Use só se a documentação do app pedir e você confiar nele.</p>

      <InstallRows title="Pastas do servidor" hint="Para mídia, documentos ou um HD. O app enxerga a pasta de verdade, e ela não entra no backup de /srv/stacks." add="Incluir pasta" blank={{ host: '', container: '', read_only: true }} bind:rows={options.host_folders} let:i>
        <input class="vl-input" placeholder="/mnt/hd/filmes" aria-label="Pasta no servidor" autocapitalize="none" bind:value={options.host_folders[i].host} />
        <input class="vl-input" placeholder="/filmes no container" aria-label="Pasta no container" autocapitalize="none" bind:value={options.host_folders[i].container} />
        <label><input type="checkbox" bind:checked={options.host_folders[i].read_only} /> Só leitura</label>
        {#if dockerSocket(options.host_folders[i].host)}
          <p class="warn">Isto dá ao app o controle do Docker, ou seja, de todo o servidor. Use só se a documentação do app pedir.</p>
        {/if}
      </InstallRows>

      <InstallRows title="Dispositivos" hint="Como placa de vídeo (/dev/dri) ou adaptador Zigbee (/dev/ttyUSB0)." add="Incluir dispositivo" blank={{ host: '', container: '' }} bind:rows={options.devices} let:i>
        <input class="vl-input" placeholder="/dev/dri" aria-label="Dispositivo no servidor" autocapitalize="none" bind:value={options.devices[i].host} />
        <input class="vl-input" placeholder="No container: o mesmo" aria-label="Dispositivo no container" autocapitalize="none" bind:value={options.devices[i].container} />
      </InstallRows>


      <label>Rede
        <select class="vl-select" bind:value={options.network}>
          <option value="proxy">Só a proxy (recomendado)</option>
          {#each networks as net}<option value={net}>{net}, além da proxy</option>{/each}
          {#if options.network !== 'proxy' && options.network !== 'host' && !networks.includes(options.network)}
            <option value={options.network}>{options.network}</option>
          {/if}
          <option value="host">Rede do servidor (host)</option>
        </select>
      </label>
      {#if networkError}<p>{networkError}</p>{/if}
      {#if options.network !== 'proxy' && options.network !== 'host'}
        <p>O app entra na proxy, para o Traefik alcançá-lo, e também em {options.network}.</p>
      {/if}
      {#if options.network === 'host'}
        <p>O app abre direto na porta {port} do servidor{hasDomain ? ', pelo IP e sem o domínio nem a tela de login' : ''}. As portas adicionais não se aplicam.</p>
      {/if}

      <label>Permissões do sistema (cap_add)
        <select class="vl-select caps" multiple size="5" bind:value={options.capabilities}>
          {#each CAPABILITIES as cap}<option value={cap}>{cap}</option>{/each}
        </select>
      </label>
      {#if needsSocket || options.docker_socket}
        <div class="socket">
          <label class="check"><input type="checkbox" bind:checked={options.docker_socket} /> Conversar com o Docker do servidor (docker.sock)</label>
          <p class="warn">Dá ao app controle total do servidor: ele cria, altera e apaga qualquer container e lê o que estiver neles. Marque só se a documentação do app pedir, como Dozzle, Portainer ou Beszel.</p>
        </div>
      {/if}
      <label class="check"><input type="checkbox" bind:checked={options.privileged} /> Modo privilegiado: acesso total ao servidor</label>
    </div>
  </div>
</details>

<style>
  details { border: 1px solid var(--vl-border-strong); border-radius: 12px; min-width: 0; }
  summary { padding: 12px; cursor: pointer; font-size: 14px; font-weight: 600; }
  summary span { font-weight: 400; font-size: 13px; color: var(--vl-text-muted); }
  .body { padding: 4px 12px 14px; display: flex; flex-direction: column; gap: 14px; }
  .fields { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 180px), 1fr)); gap: 12px; }
  label { display: flex; flex-direction: column; gap: 5px; font-size: 13px; }
  .check { flex-direction: row; align-items: center; gap: 8px; font-size: 14px; }
  .code { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
  .caps { height: auto; }
  .socket { display: flex; flex-direction: column; gap: 6px; padding: 10px; border-radius: 8px; border: 2px solid var(--vl-red); }
  .danger { display: flex; flex-direction: column; gap: 12px; padding: 12px; border-radius: 10px; border: 1px solid var(--vl-amber); min-width: 0; }
  h3, p { margin: 0; }
  h3 { font-size: 14px; }
  p { font-size: 13px; color: var(--vl-text-muted); overflow-wrap: anywhere; }
  p.warn { color: var(--vl-red); }
</style>
