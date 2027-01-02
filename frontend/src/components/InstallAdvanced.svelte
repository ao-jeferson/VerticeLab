<script>
  // Opções avançadas da instalação, fechadas por padrão. As regras e os limites estão em app/app_options.py.
  import { onMount } from 'svelte';
  import { t } from '../lib/i18n.js';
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
    catch { networkError = $t('st.adv.networksFail'); }
  });
  const dockerSocket = (path) => /(^|\/)docker\.sock$/.test(path || '');
</script>

<details>
  <summary>{$t('st.adv.title')} <span>{$t('st.adv.subtitle')}</span></summary>
  <div class="body">
    {#if options.network !== 'host'}
      <InstallRows title={$t('st.adv.extraPorts')} hint={$t('st.adv.extraPortsHint')} add={$t('st.adv.addPort')} blank={{ host: '', container: '', protocol: 'tcp' }} bind:rows={options.ports} let:i>
        <input class="vl-input" type="number" min="1" max="65535" placeholder={$t('st.adv.onServer')} aria-label={$t('st.adv.portOnServer')} bind:value={options.ports[i].host} />
        <input class="vl-input" type="number" min="1" max="65535" placeholder={$t('st.adv.inContainer')} aria-label={$t('st.adv.portInContainer')} bind:value={options.ports[i].container} />
        <select class="vl-select" aria-label={$t('st.adv.protocol')} bind:value={options.ports[i].protocol}><option value="tcp">TCP</option><option value="udp">UDP</option></select>
      </InstallRows>
    {/if}

    <div class="fields">
      <label>{$t('st.adv.restart')}
        <select class="vl-select" bind:value={options.restart}>
          <option value="unless-stopped">{$t('st.adv.restartUnless')}</option>
          <option value="always">{$t('st.adv.restartAlways')}</option>
          <option value="on-failure">{$t('st.adv.restartOnFailure')}</option>
          <option value="no">{$t('st.adv.restartNever')}</option>
        </select>
      </label>
      <label>{$t('st.adv.memoryLimit')}<input class="vl-input" type="number" min="16" placeholder={$t('st.adv.noLimit')} bind:value={options.memory_mb} /></label>
      <label>{$t('st.adv.cpuPriority')}
        <select class="vl-select" bind:value={options.cpu}>
          <option value="low">{$t('st.adv.cpuLow')}</option>
          <option value="normal">{$t('st.adv.cpuNormal')}</option>
          <option value="high">{$t('st.adv.cpuHigh')}</option>
        </select>
      </label>
    </div>
    <label>{$t('st.adv.command')}<input class="vl-input code" placeholder={$t('st.adv.commandPlaceholder')} autocapitalize="none" spellcheck="false" bind:value={options.command} /></label>

    <div class="danger">
      <h3>{$t('st.adv.serverAccess')}</h3>
      <p>{$t('st.adv.serverAccessHelp')}</p>

      <InstallRows title={$t('st.adv.hostFolders')} hint={$t('st.adv.hostFoldersHint')} add={$t('st.adv.addFolder')} blank={{ host: '', container: '', read_only: true }} bind:rows={options.host_folders} let:i>
        <input class="vl-input" placeholder="/mnt/hd/filmes" aria-label={$t('st.adv.folderOnServer')} autocapitalize="none" bind:value={options.host_folders[i].host} />
        <input class="vl-input" placeholder={$t('st.adv.folderInContainerPlaceholder')} aria-label={$t('st.adv.folderInContainer')} autocapitalize="none" bind:value={options.host_folders[i].container} />
        <label><input type="checkbox" bind:checked={options.host_folders[i].read_only} /> {$t('st.adv.readOnly')}</label>
        {#if dockerSocket(options.host_folders[i].host)}
          <p class="warn">{$t('st.adv.dockerSocketWarn')}</p>
        {/if}
      </InstallRows>

      <InstallRows title={$t('st.adv.devices')} hint={$t('st.adv.devicesHint')} add={$t('st.adv.addDevice')} blank={{ host: '', container: '' }} bind:rows={options.devices} let:i>
        <input class="vl-input" placeholder="/dev/dri" aria-label={$t('st.adv.deviceOnServer')} autocapitalize="none" bind:value={options.devices[i].host} />
        <input class="vl-input" placeholder={$t('st.adv.deviceInContainerPlaceholder')} aria-label={$t('st.adv.deviceInContainer')} autocapitalize="none" bind:value={options.devices[i].container} />
      </InstallRows>


      <label>{$t('st.adv.network')}
        <select class="vl-select" bind:value={options.network}>
          <option value="proxy">{$t('st.adv.networkProxy')}</option>
          {#each networks as net}<option value={net}>{$t('st.adv.networkAlsoProxy').replace('{net}', net)}</option>{/each}
          {#if options.network !== 'proxy' && options.network !== 'host' && !networks.includes(options.network)}
            <option value={options.network}>{options.network}</option>
          {/if}
          <option value="host">{$t('st.adv.networkHost')}</option>
        </select>
      </label>
      {#if networkError}<p>{networkError}</p>{/if}
      {#if options.network !== 'proxy' && options.network !== 'host'}
        <p>{$t('st.adv.networkAlsoHelp').replace('{network}', options.network)}</p>
      {/if}
      {#if options.network === 'host'}
        <p>{$t('st.adv.networkHostHelp').replace('{port}', port).replace('{suffix}', hasDomain ? $t('st.adv.networkHostSuffix') : '')}</p>
      {/if}

      <label>{$t('st.adv.capabilities')}
        <select class="vl-select caps" multiple size="5" bind:value={options.capabilities}>
          {#each CAPABILITIES as cap}<option value={cap}>{cap}</option>{/each}
        </select>
      </label>
      {#if needsSocket || options.docker_socket}
        <div class="socket">
          <label class="check"><input type="checkbox" bind:checked={options.docker_socket} /> {$t('st.adv.dockerSocket')}</label>
          <p class="warn">{$t('st.adv.dockerSocketHelp')}</p>
        </div>
      {/if}
      <label class="check"><input type="checkbox" bind:checked={options.privileged} /> {$t('st.adv.privileged')}</label>
    </div>
  </div>
</details>

<style>
  details { border: 1px solid var(--vl-border-strong); border-radius: 10px; min-width: 0; }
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
