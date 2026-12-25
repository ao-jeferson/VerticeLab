<script>
  // Assistente de primeiro uso: uma etapa por vez. Cada etapa grava na API
  // (/api/auth/password e /api/setup/*). Ao concluir, o backend sobe Traefik,
  // Cloudflare, Komodo e Kopia com o domínio e o token salvos aqui.
  import { createEventDispatcher } from 'svelte';
  import { api, apiPost } from '../lib/api.js';
  import { t } from '../lib/i18n.js';
  import VersionTag from './VersionTag.svelte';
  import Loading from './Loading.svelte';

  export let user = null;
  export let status = { steps: {} };

  const dispatch = createEventDispatcher();

  // Recomeçar: apaga o que foi preenchido e volta ao primeiro passo (usa o mesmo reset das Configurações).
  async function restart() {
    if (!confirm($t('wizard.restart.confirm'))) return;
    busy = true;
    try {
      await apiPost('/api/setup/reset', { confirm: 'RESETAR' });
      dispatch('reset');
    } catch (e) { fail(e); }
    finally { busy = false; }
  }
  const STEPS = ['Administrador', 'Acesso', 'Repositório', 'Token', 'Concluir'];

  // Retoma na primeira etapa que falta, com o que já foi salvo (tokens não voltam da API).
  const saved = status?.saved || {};
  let steps = status?.steps || {};
  let step = status?.needs_account ? 0 : !steps.domain ? 1 : !steps.repo ? 2 : !steps.github_token ? 3 : 4;
  let adminUser = '', next = '', confirm = '';
  let domain = saved.domain || '', tunnelToken = '', exposure = saved.exposure === 'direct' ? 'direct' : 'tunnel', acmeEmail = saved.acme_email || '';
  let hasTunnelToken = !!saved.tunnel_token;
  let repoUrl = saved.repo_url || '', branch = saved.branch || 'main', gitEmail = saved.git_user_email || '';
  let token = '';
  let busy = false, err = '', warning = '';

  function fail(e) {
    // Sessão perdida no meio do assistente: quem controla a tela mostra o login e volta para cá.
    if (e.status === 401) { dispatch('login'); return; }
    err = e.message || 'Algo deu errado. Tente de novo.';
  }

  function goTo(i) {
    if (busy || i >= step || i === 0) return;
    err = '';
    step = i;
  }

  // O painel é recriado ao concluir: espera o processo novo responder antes de abrir o login.
  async function waitRestart(bootId) {
    const deadline = Date.now() + 90000;
    while (Date.now() < deadline) {
      await new Promise((r) => setTimeout(r, 1500));
      const s = await api('/api/setup/status').catch(() => null);
      if (s?.boot_id && s.boot_id !== bootId) return;
    }
    throw new Error('A configuração foi concluída, mas o painel ainda não voltou. Recarregue a página em instantes.');
  }

  async function saveAccount() {
    err = '';
    if (next !== confirm) { err = 'As senhas não conferem.'; return; }
    busy = true;
    try {
      // Cria o administrador e já abre a sessão: as próximas etapas usam o cookie.
      await apiPost('/api/setup/account', { username: adminUser.trim(), password: next });
      next = confirm = '';
      step = 1;
    } catch (e) { fail(e); }
    finally { busy = false; }
  }

  async function saveDomain() {
    err = '';
    const d = domain.trim().toLowerCase();
    // Domínio em branco: acesso só pelo IP.
    if (d && !/^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$/.test(d)) { err = 'Informe um domínio válido, como exemplo.com, ou deixe em branco.'; return; }
    busy = true;
    try {
      await apiPost('/api/setup/domain', { domain: d, exposure: d ? exposure : 'local', cloudflare_tunnel_token: tunnelToken.trim(), acme_email: acmeEmail.trim() });
      if (tunnelToken.trim()) hasTunnelToken = true;
      if (!d || exposure === 'direct') hasTunnelToken = false;
      tunnelToken = '';
      steps = { ...steps, domain: true };
      step = 2;
    } catch (e) { fail(e); }
    finally { busy = false; }
  }

  async function saveRepo() {
    err = '';
    const url = repoUrl.trim();
    if (!/^https:\/\/\S+$/.test(url)) { err = 'Informe a URL HTTPS do repositório, como https://github.com/usuario/repo.git.'; return; }
    busy = true;
    try {
      await apiPost('/api/setup/config', { repo_url: url, branch: branch.trim() || 'main', git_user_email: gitEmail.trim() });
      steps = { ...steps, repo: true };
      step = 3;
    } catch (e) { fail(e); }
    finally { busy = false; }
  }

  async function saveToken() {
    err = '';
    busy = true;
    try {
      // O token vai no mesmo endpoint; o repositório é reenviado porque a API exige a URL.
      const r = await apiPost('/api/setup/config', {
        repo_url: repoUrl.trim(), branch: branch.trim() || 'main',
        git_user_email: gitEmail.trim(), github_token: token.trim(), check: true,
      });
      steps = r.steps;
      warning = r.warning || '';
      token = '';
      step = 4;
    } catch (e) { fail(e); }
    finally { busy = false; }
  }

  // Endereços de acesso, mostrados antes e depois de concluir.
  let access = null, finished = false, finishing = false, progress = { phase: '', services: [] }, notes = [], copied = false;
  async function loadAccess() {
    access = await api('/api/setup/access').catch(() => null);
  }
  // Na etapa Acesso entram só os IPs; na última, os links da configuração salva.
  $: if ((step === 1 || step === 4) && !finished) loadAccess();
  $: accessText = access
    ? ['VerticeLab: endereços de acesso', '', 'Rede local', ...access.local.map((l) => `${l.name}: ${l.url}`),
       '', 'Público', ...access.public.map((l) => `${l.name}: ${l.url}`), access.public_note].join('\n').trim() + '\n'
    : '';

  async function copyAccess() {
    try {
      await navigator.clipboard.writeText(accessText);
    } catch {
      // Por HTTP no IP o navegador bloqueia navigator.clipboard.
      const area = document.createElement('textarea');
      area.value = accessText;
      document.body.appendChild(area);
      area.select();
      document.execCommand('copy');
      area.remove();
    }
    copied = true;
    setTimeout(() => (copied = false), 2000);
  }

  function downloadAccess() {
    const link = document.createElement('a');
    link.href = URL.createObjectURL(new Blob([accessText], { type: 'text/plain' }));
    link.download = 'verticelab-enderecos.txt';
    link.click();
    URL.revokeObjectURL(link.href);
  }

  const STATE_TEXT = { waiting: 'aguardando', starting: 'iniciando', failing: 'reiniciando', ready: 'pronto' };

  // Acompanha o estado dos serviços enquanto a conclusão roda no servidor.
  async function watchProgress() {
    while (finishing) {
      const p = await api('/api/setup/progress').catch(() => null);
      if (p?.phase && finishing) progress = p;
      await new Promise((r) => setTimeout(r, 1500));
    }
  }

  async function finish() {
    if (busy) return;
    err = '';
    busy = finishing = true;
    progress = { phase: 'Baixando e iniciando os serviços', services: [] };
    watchProgress();
    try {
      const r = await apiPost('/api/setup/complete', {});
      finishing = false;
      notes = r.warnings || [];
      if (!r.restarting) notes = [...notes, 'O painel não pôde ser reiniciado. Rode o install.sh de novo no servidor.'];
      else {
        progress = { ...progress, phase: 'Reiniciando o painel' };
        try { await waitRestart(r.boot_id); } catch (e) { notes = [...notes, e.message]; }
      }
      // Sem nada a avisar, vai direto para o login.
      if (notes.length) finished = true;
      else dispatch('done');
    } catch (e) {
      if (e.status) fail(e);
      else err = 'A conexão com o painel caiu durante a conclusão. Tente de novo.';
    } finally { busy = finishing = false; }
  }
</script>

<section class="wiz vl-glass">
  <header class="wiz-head">
    <div class="wiz-brand">
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <path d="M4 5L12 19L20 5H15.5L12 11.5L8.5 5H4Z" fill="var(--vl-accent)" />
      </svg>
      <span>VerticeLab</span>
    </div>
    <span class="wiz-counter">{step + 1} / {STEPS.length}</span>
  </header>
  {#if !finished}<button class="wiz-restart" type="button" on:click={restart} disabled={busy}>{$t('wizard.restart')}</button>{/if}

  <h1 class="wiz-title">{finished ? 'Instalação concluída' : STEPS[step]}</h1>
  <ol class="wiz-steps" aria-label="Etapas do assistente">
    {#each STEPS as label, i}
      <li class:done={i < step} class:active={i === step}>
        <span class="wiz-dot"></span>
        {#if i > 0 && i < step}
          <button class="wiz-back" type="button" on:click={() => goTo(i)} disabled={busy}>{label}</button>
        {:else}{label}{/if}
      </li>
    {/each}
  </ol>

  {#if step === 0}
    <form class="wiz-form" on:submit|preventDefault={saveAccount}>
      <p class="muted">Crie o administrador do painel. Esta conta entra no VerticeLab depois da configuração.</p>
      <label class="field">Usuário <input class="vl-input" bind:value={adminUser} autocomplete="username" required /></label>
      <label class="field">Senha <input class="vl-input" type="password" bind:value={next} autocomplete="new-password" required /></label>
      <label class="field">Confirmar senha <input class="vl-input" type="password" bind:value={confirm} autocomplete="new-password" required /></label>
      {#if err}<p class="wiz-error" role="alert">{err}</p>{/if}
      <button class="vl-btn vl-btn-primary vl-btn-lg wiz-submit" type="submit" disabled={busy}>{#if busy}<Loading inline text="Criando…" />{:else}Criar administrador{/if}</button>
    </form>

  {:else if step === 1}
    <form class="wiz-form" on:submit|preventDefault={saveDomain}>
      <p class="muted">O domínio é opcional. Em branco, o painel, o Komodo e os apps abrem pelo IP do servidor, e o Kopia fica sem endereço. Com um domínio, o painel, o Komodo e o Kopia ficam em subdomínios dele.</p>
      <dl class="ips">
        <div><dt>IP na rede local</dt><dd>{#if access}{access.lan_ip || location.hostname}{:else}<Loading inline text="Consultando…" />{/if}</dd></div>
        <div><dt>IP público</dt><dd>{#if access}{access.wan_ip || 'Não foi possível descobrir agora'}{:else}<Loading inline text="Consultando…" />{/if}</dd></div>
      </dl>
      <label class="field">Domínio (opcional) <input class="vl-input" bind:value={domain} on:input={() => (err = '')} placeholder="exemplo.com" /></label>
      {#if domain.trim()}
      <fieldset class="exposure">
        <legend>Como o domínio chega até aqui</legend>
        <label class="radio"><input type="radio" bind:group={exposure} value="tunnel" /> Cloudflare Tunnel (sem abrir portas)</label>
        <label class="radio"><input type="radio" bind:group={exposure} value="direct" /> Acesso direto (portas 80 e 443 abertas, HTTPS automático)</label>
      </fieldset>
      {#if exposure === 'tunnel'}
        <label class="field">Token do túnel Cloudflare <input class="vl-input" type="password" bind:value={tunnelToken} autocomplete="off" placeholder="opcional" /></label>
        {#if hasTunnelToken}<p class="muted">Já existe um token salvo. Deixe em branco para manter.</p>{/if}
        <p class="muted">Sem o token do túnel, só o painel abre, e apenas na rede local, pela porta 8000. Ele é criado no painel Zero Trust da Cloudflare, em Networks → Tunnels.</p>
      {:else}
        <label class="field">E-mail para o certificado <input class="vl-input" type="email" bind:value={acmeEmail} autocomplete="email" placeholder="opcional" /></label>
        <p class="muted">O DNS do domínio precisa apontar para este servidor, e as portas 80 e 443 do roteador precisam chegar aqui. Os certificados são emitidos pelo Let's Encrypt.</p>
      {/if}
      {/if}
      {#if err}<p class="wiz-error" role="alert">{err}</p>{/if}
      <button class="vl-btn vl-btn-primary vl-btn-lg wiz-submit" type="submit" disabled={busy}>{#if busy}<Loading inline text="Salvando…" />{:else}{domain.trim() ? 'Salvar domínio' : 'Continuar sem domínio, só com o IP'}{/if}</button>
    </form>

  {:else if step === 2}
    <form class="wiz-form" on:submit|preventDefault={saveRepo}>
      <p class="muted">Repositório GitOps que guarda o estado dos apps. Use uma URL HTTPS.</p>
      <label class="field">URL do repositório <input class="vl-input" bind:value={repoUrl} placeholder="https://github.com/usuario/repo.git" required /></label>
      <label class="field">Branch <input class="vl-input" bind:value={branch} /></label>
      <label class="field">E-mail para os commits <input class="vl-input" type="email" bind:value={gitEmail} placeholder="opcional" /></label>
      {#if err}<p class="wiz-error" role="alert">{err}</p>{/if}
      <button class="vl-btn vl-btn-primary vl-btn-lg wiz-submit" type="submit" disabled={busy}>{#if busy}<Loading inline text="Salvando…" />{:else}Salvar repositório{/if}</button>
    </form>

  {:else if step === 3}
    <form class="wiz-form" on:submit|preventDefault={saveToken}>
      <p class="muted">O token (PAT) é a chave que deixa o VerticeLab ler e publicar no repositório. Fica guardado no banco e não é exibido de volta.</p>
      <ol class="wiz-list muted">
        <li>No GitHub, abra Settings → Developer settings → Personal access tokens → Fine-grained tokens.</li>
        <li>Clique em Generate new token e escolha só o repositório GitOps.</li>
        <li>Em Repository permissions → Contents, marque Read and write.</li>
        <li>Gere o token e cole aqui. Ele começa com github_pat_.</li>
      </ol>
      <label class="field">Token <input class="vl-input" type="password" bind:value={token} autocomplete="off" placeholder="opcional agora" /></label>
      {#if steps.github_token}<p class="muted">Já existe um token salvo. Deixe em branco para manter.</p>{/if}
      {#if err}<p class="wiz-error" role="alert">{err}</p>{/if}
      <button class="vl-btn vl-btn-primary vl-btn-lg wiz-submit" type="submit" disabled={busy}>{#if busy}<Loading inline text="Conferindo o repositório…" />{:else}{token.trim() ? 'Salvar token' : steps.github_token ? 'Manter token salvo' : 'Continuar sem token'}{/if}</button>
    </form>

  {:else}
    <div class="wiz-form">
      {#if finished}
      <p class="muted">Os serviços estão no ar. Leia o aviso abaixo e guarde os endereços antes de entrar.</p>
      {:else if busy}
      <div class="progress">
        <Loading text={progress.phase} />
        <ul>
          {#each progress.services as s (s.name)}
            <li class={s.state}><span class="wiz-dot"></span>{s.label}<span class="state">{STATE_TEXT[s.state]}</span></li>
          {/each}
        </ul>
        <p class="muted">Na primeira vez, baixar os serviços pode levar alguns minutos. Não feche esta página.</p>
      </div>
      {:else}
      <p class="muted">Guarde os endereços abaixo. Ao concluir, os serviços sobem, o painel confere cada um e abre o login.</p>
      <ul class="wiz-list">
        <li>Domínio: {domain.trim().toLowerCase() || 'sem domínio, acesso pelo IP'}</li>
        <li>Repositório: {repoUrl.trim() || 'salvo'} ({branch.trim() || 'main'})</li>
        <li>Token do GitHub: {steps.github_token ? 'salvo' : 'não configurado'}</li>
      </ul>
      {/if}
      {#if access}
        <div class="access">
          <h2>Rede local</h2>
          {#each access.local as l}<p>{l.name}: <a href={l.url} target="_blank" rel="noreferrer">{l.url}</a></p>{/each}
          {#if !access.local.length}<p class="muted">Use o endereço que está aberto agora: {location.origin}</p>{/if}
          <h2>Público</h2>
          {#each access.public as l}<p>{l.name}: <a href={l.url} target="_blank" rel="noreferrer">{l.url}</a></p>{/each}
          {#if access.public_note}<p class="muted">{access.public_note}</p>{/if}
          <div class="access-actions">
            <button class="vl-btn" type="button" on:click={copyAccess}>{copied ? 'Copiado' : 'Copiar endereços'}</button>
            <button class="vl-btn" type="button" on:click={downloadAccess}>Baixar em .txt</button>
          </div>
        </div>
      {/if}
      {#if warning && !finished}<p class="wiz-warning" role="status">{warning}</p>{/if}
      {#each notes as note}<p class="wiz-warning" role="status">{note}</p>{/each}
      {#if err}<p class="wiz-error" role="alert">{err}</p>{/if}
      {#if finished}
        <button class="vl-btn vl-btn-primary vl-btn-lg wiz-submit" on:click={() => dispatch('done')}>Ir para o login</button>
      {:else}
        <button class="vl-btn vl-btn-primary vl-btn-lg wiz-submit" on:click={finish} disabled={busy}>{#if busy}<Loading inline text="Configurando…" />{:else}{err ? 'Tentar de novo' : 'Concluir configuração'}{/if}</button>
      {/if}
    </div>
  {/if}
  <VersionTag />
</section>

<style>
  .exposure { border: 0; padding: 0; margin: 0; display: flex; flex-direction: column; gap: 8px; }
  .exposure legend { font-size: 12.5px; color: var(--vl-text-muted); margin-bottom: 4px; }
  .radio { display: flex; gap: 8px; align-items: center; font-size: 13.5px; }
  .wiz {
    width: min(560px, 92vw);
    margin: 8vh auto;
    padding: 28px;
    border-radius: var(--vl-radius-lg);
    color: var(--vl-text);
  }
  .wiz-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 18px;
  }
  .wiz-brand {
    display: flex;
    align-items: center;
    gap: 8px;
    font-weight: 700;
    letter-spacing: 0.02em;
  }
  .wiz-restart {
    background: none;
    border: 0;
    padding: 0;
    margin: -4px 0 12px;
    font-size: 12px;
    color: var(--vl-text-muted);
    text-decoration: underline;
    cursor: pointer;
    align-self: flex-start;
  }
  .wiz-counter {
    font-size: 12px;
    color: var(--vl-text-muted);
  }
  .wiz-title {
    margin: 0 0 14px;
    font-size: 22px;
    font-weight: 700;
  }
  .wiz-steps {
    list-style: none;
    padding: 0;
    margin: 0 0 22px;
    display: flex;
    flex-wrap: wrap;
    gap: 8px 14px;
    font-size: 12px;
    color: var(--vl-text-muted);
  }
  .wiz-steps li {
    display: flex;
    align-items: center;
    gap: 6px;
  }
  .wiz-dot {
    width: 8px;
    height: 8px;
    border-radius: 999px;
    border: 1px solid var(--vl-border-strong);
  }
  .wiz-steps li.done .wiz-dot {
    background: var(--vl-green);
    border-color: var(--vl-green);
  }
  .wiz-steps li.active {
    color: var(--vl-text);
    font-weight: 600;
  }
  .wiz-steps li.active .wiz-dot {
    background: var(--vl-accent);
    border-color: var(--vl-accent);
  }
  .wiz-form {
    display: flex;
    flex-direction: column;
    gap: 14px;
  }
  .field {
    display: flex;
    flex-direction: column;
    gap: 6px;
    font-size: 12.5px;
    color: var(--vl-text-muted);
  }
  .wiz-list {
    margin: 0;
    padding-left: 18px;
    display: flex;
    flex-direction: column;
    gap: 6px;
    font-size: 13px;
  }
  .wiz-error {
    margin: 0;
    color: var(--vl-red);
    font-size: 13px;
  }
  .ips { margin: 0; display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 8px 16px; }
  .ips dt { font-size: 12.5px; color: var(--vl-text-muted); }
  .ips dd { margin: 2px 0 0; font-size: 15px; font-weight: 600; overflow-wrap: anywhere; }
  .access { display: flex; flex-direction: column; gap: 6px; font-size: 13.5px; }
  .access h2 { margin: 8px 0 0; font-size: 13px; font-weight: 600; }
  .access p { margin: 0; overflow-wrap: anywhere; }
  .access a { color: var(--vl-accent-text); }
  .access-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 8px; }
  .progress { display: flex; flex-direction: column; gap: 10px; }
  .progress ul { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; font-size: 13.5px; }
  .progress li { display: flex; align-items: center; gap: 8px; }
  .progress .state { margin-left: auto; font-size: 12.5px; color: var(--vl-text-muted); }
  .progress .ready .wiz-dot { background: var(--vl-green); border-color: var(--vl-green); }
  .progress .starting .wiz-dot { background: var(--vl-amber); border-color: var(--vl-amber); }
  .progress .failing .wiz-dot { background: var(--vl-red); border-color: var(--vl-red); }
  .wiz-warning {
    margin: 0;
    color: var(--vl-amber, #f59e0b);
    font-size: 13px;
  }
  .wiz-back {
    background: none;
    border: 0;
    padding: 0;
    font: inherit;
    color: inherit;
    cursor: pointer;
  }
  .wiz-back:hover { color: var(--vl-text); text-decoration: underline; }
  .wiz-submit {
    width: 100%;
    margin-top: 4px;
  }
  .muted {
    margin: 0;
    font-size: 13px;
    color: var(--vl-text-muted);
  }
</style>
