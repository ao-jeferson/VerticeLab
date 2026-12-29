/* Site do VerticeLab: idioma (pt-BR e en) e novidades das releases do GitHub.
 * Sem token e sem dado de servidor. Lê só a API pública de releases. */
(function () {
  "use strict";

  var REPO = "ao-jeferson/VerticeLab";
  var API = "https://api.github.com/repos/" + REPO + "/releases?per_page=12";

  var T = {
    pt: {
      skip: "Pular para o conteúdo",
      title_index: "VerticeLab, painel open source para homelab",
      title_notes: "Notas de versão | VerticeLab",
      lang_label: "Idioma",
      nav_features: "Recursos", nav_how: "Como funciona", nav_news: "Novidades",
      nav_notes: "Notas de versão", nav_req: "Requisitos", nav_code: "Código",
      eyebrow: "Produto open source · HadesTech",
      hero_h1: "Seu homelab, guardado no Git.",
      hero_lead: "VerticeLab é um painel para servidores domésticos orientado a GitOps. Cada app instalado vira um arquivo <code>docker-compose.yml</code> num repositório Git, então toda mudança pode ser revisada, revertida ou recriada.",
      btn_code: "Ver o código no GitHub", btn_install: "Como instalar", btn_hades: "Página na HadesTech",
      features_h2: "O que ele faz",
      features_sub: "Um painel só para instalar, acompanhar e proteger os apps do seu servidor, sem perder o controle sobre a configuração.",
      f1_h: "Loja GitOps", f1_p: "Instala apps a partir de um catálogo verificado. Antes de publicar, você vê a pré-visualização do arquivo e confirma. Só aparecem apps com imagem conferida no registro.",
      f2_h: "Configuração no Git", f2_p: "O Komodo sincroniza o repositório e sobe ou atualiza as stacks. O histórico de mudanças fica no Git, não escondido no servidor.",
      f3_h: "Backup por app", f3_p: "Backups criptografados e deduplicados com Kopia, com agenda e restauração feitas pelo próprio painel.",
      f4_h: "Atualizações com volta automática", f4_p: "O painel avisa quando há versão nova. Ao atualizar, ele faz backup, grava a versão no Git, confere se o app abre e volta à versão anterior se não abrir.",
      f5_h: "Monitoramento do host", f5_p: "CPU, memória, discos, rede e temperatura, com histórico, gráficos e alertas. Os avisos podem ir para o ntfy.",
      f6_h: "Acesso pelo IP, sem obrigação de domínio", f6_p: "Funciona direto pelo endereço do servidor. Domínio e túnel são opcionais. Quem quiser publicar apps na internet pode usar Traefik e Cloudflare Tunnel.",
      f7_h: "Painel no celular", f7_p: "A interface se adapta ao celular, com busca (Ctrl+K), terminal e logs de cada app.",
      f8_h: "Assistente de primeiro uso", f8_p: "Em cinco etapas você cria o administrador, define o acesso, informa o repositório e conclui a configuração. No fim, os endereços de acesso ficam prontos para salvar.",
      how_h2: "Como funciona", how_sub: "Uma instalação em uma máquina Debian limpa, com git e acesso root.",
      s1: "<strong>Clone o repositório.</strong> Use <code>git clone</code> para ter o caminho de atualização pelas releases.",
      s2: "<strong>Rode o instalador.</strong> O script instala o Docker, cria as pastas e gera os segredos em um arquivo com permissão restrita. Nenhum domínio é pedido nessa etapa.",
      s3: "<strong>Conclua o assistente</strong> no navegador, pelo endereço local do servidor. Ao final, ele mostra os endereços de acesso para você salvar.",
      s4: "<strong>Instale apps pela loja.</strong> Cada um vira um arquivo no seu repositório Git, com backup e atualização prontos para usar.",
      notice: "O instalador não abre portas no firewall e não habilita o ufw automaticamente. Em rede local, use o painel pela rede de casa ou por VPN. O acesso pelo IP usa HTTP, então evite expor essa porta direto na internet.",
      req_h2: "Requisitos", req_sub: "Simples de manter: o painel roda em containers e a configuração fica no Git.",
      req1: "Debian 13 (trixie) ou Debian minimal, com acesso à internet",
      req2: "Acesso root (sudo)",
      req3: "Opcional: domínio e token do Cloudflare Tunnel, para acesso externo",
      req4: "Um repositório Git HTTPS para guardar as stacks e um token de acesso para o VerticeLab fazer push",
      cmp_h2: "Como ele se compara", cmp_sub: "Cada projeto atende a uma necessidade. O VerticeLab foca em GitOps, backup por app e volta automática nas atualizações.",
      cmp_th1: "Tipo de projeto", cmp_th2: "Exemplos", cmp_th3: "Diferença do VerticeLab",
      cmp_r1a: "Motor GitOps para Docker", cmp_r1b: "Komodo usado sozinho", cmp_r1c: "O VerticeLab usa o Komodo como motor e acrescenta loja, assistente e painel.",
      cmp_r2a: "Painéis que instalam apps", cmp_r2b: "Cosmos, CasaOS, Runtipi", cmp_r2c: "A configuração fica no Git, então cada mudança pode ser revisada, revertida ou recriada.",
      cmp_r3a: "Painéis de gerenciamento Docker", cmp_r3b: "Sencho, Dockhand, Arcane", cmp_r3c: "Foco no fluxo GitOps, com backup por app e volta de atualização.",
      code_h2: "Código aberto", code_sub: "O VerticeLab é publicado sob a licença MIT. Você pode usar, estudar, alterar e contribuir, inclusive em produtos fechados. Se você oferecer uma versão modificada como serviço na rede, também precisa disponibilizar o código dela.",
      btn_repo: "Repositório no GitHub", btn_readme: "Leia o README", btn_roadmap: "Roadmap", btn_contrib: "Como contribuir", btn_releases: "Releases no GitHub",
      news_h2: "Novidades das releases", news_sub: "Lidas direto das releases públicas do GitHub, a cada visita.",
      news_loading: "Buscando as releases no GitHub…",
      news_error: "Não foi possível buscar as releases agora. Estas são as notas da última versão gerada com o site:",
      news_note: "As notas das releases são escritas em português.",
      news_highlights: "Destaques", news_view: "Ver release", news_pre: "Pré-lançamento", news_all: "Ver todas as notas de versão",
      current_version: "Versão atual", see_all: "Ver todas as novidades",
      footer_text: "VerticeLab é um produto open source da HadesTech.", footer_license: "Licença MIT",
      notes_title: "Notas de versão",
      notes_sub: "Gerado automaticamente a partir do CHANGELOG do repositório, a cada release.",
      notes_home: "Início", notes_gh: "Releases no GitHub"
    },
    en: {
      skip: "Skip to content",
      title_index: "VerticeLab, open source homelab dashboard",
      title_notes: "Release notes | VerticeLab",
      lang_label: "Language",
      nav_features: "Features", nav_how: "How it works", nav_news: "What's new",
      nav_notes: "Release notes", nav_req: "Requirements", nav_code: "Code",
      eyebrow: "Open source product · HadesTech",
      hero_h1: "Your homelab, kept in Git.",
      hero_lead: "VerticeLab is a dashboard for home servers built around GitOps. Each installed app becomes a <code>docker-compose.yml</code> file in a Git repository, so every change can be reviewed, reverted or rebuilt.",
      btn_code: "View the code on GitHub", btn_install: "How to install", btn_hades: "HadesTech page",
      features_h2: "What it does",
      features_sub: "One dashboard to install, watch and protect the apps on your server, without losing control of the configuration.",
      f1_h: "GitOps store", f1_p: "Installs apps from a verified catalog. Before publishing, you see a preview of the file and confirm. Only apps with an image checked in the registry appear.",
      f2_h: "Configuration in Git", f2_p: "Komodo syncs the repository and starts or updates the stacks. The change history lives in Git, not hidden on the server.",
      f3_h: "Backup per app", f3_p: "Encrypted, deduplicated backups with Kopia, with schedules and restores done from the dashboard itself.",
      f4_h: "Updates with automatic rollback", f4_p: "The dashboard tells you when a new version exists. When updating, it makes a backup, records the version in Git, checks that the app opens, and goes back to the previous version if it doesn't.",
      f5_h: "Host monitoring", f5_p: "CPU, memory, disks, network and temperature, with history, charts and alerts. Alerts can go to ntfy.",
      f6_h: "Access by IP, no domain required", f6_p: "Works straight from the server's address. Domain and tunnel are optional. If you want to publish apps on the internet, you can use Traefik and Cloudflare Tunnel.",
      f7_h: "Phone-friendly dashboard", f7_p: "The interface adapts to phones, with search (Ctrl+K), a terminal and logs for each app.",
      f8_h: "First-run wizard", f8_p: "In five steps you create the admin, set the access, enter the repository and finish the setup. At the end, the access addresses are ready to save.",
      how_h2: "How it works", how_sub: "An install on a clean Debian machine, with git and root access.",
      s1: "<strong>Clone the repository.</strong> Use <code>git clone</code> so you can update through the releases.",
      s2: "<strong>Run the installer.</strong> The script installs Docker, creates the folders and generates the secrets in a restricted-permission file. No domain is asked at this step.",
      s3: "<strong>Finish the wizard</strong> in your browser, at the server's local address. At the end it shows the access addresses for you to save.",
      s4: "<strong>Install apps from the store.</strong> Each one becomes a file in your Git repository, with backup and updates ready to use.",
      notice: "The installer does not open firewall ports or enable ufw automatically. On a local network, use the dashboard from home or through a VPN. Access by IP uses HTTP, so avoid exposing that port directly to the internet.",
      req_h2: "Requirements", req_sub: "Easy to maintain: the dashboard runs in containers and the configuration lives in Git.",
      req1: "Debian 13 (trixie) or minimal Debian, with internet access",
      req2: "Root access (sudo)",
      req3: "Optional: a domain and a Cloudflare Tunnel token, for external access",
      req4: "An HTTPS Git repository to store the stacks, and an access token so VerticeLab can push",
      cmp_h2: "How it compares", cmp_sub: "Each project serves a different need. VerticeLab focuses on GitOps, per-app backup and automatic rollback on updates.",
      cmp_th1: "Project type", cmp_th2: "Examples", cmp_th3: "How VerticeLab differs",
      cmp_r1a: "GitOps engine for Docker", cmp_r1b: "Komodo on its own", cmp_r1c: "VerticeLab uses Komodo as its engine and adds the store, the wizard and the dashboard.",
      cmp_r2a: "Panels that install apps", cmp_r2b: "Cosmos, CasaOS, Runtipi", cmp_r2c: "The configuration lives in Git, so each change can be reviewed, reverted or rebuilt.",
      cmp_r3a: "Docker management panels", cmp_r3b: "Sencho, Dockhand, Arcane", cmp_r3c: "Focus on the GitOps flow, with per-app backup and rollback on updates.",
      code_h2: "Open source", code_sub: "VerticeLab is published under the MIT license. You can use, study, change and contribute, including in closed-source products. If you offer a modified version as a network service, you must also make its code available.",
      btn_repo: "Repository on GitHub", btn_readme: "Read the README", btn_roadmap: "Roadmap", btn_contrib: "How to contribute", btn_releases: "Releases on GitHub",
      news_h2: "Release highlights", news_sub: "Read straight from the public GitHub releases, on every visit.",
      news_loading: "Fetching releases from GitHub…",
      news_error: "Couldn't fetch the releases right now. This is the latest release notes saved with the site:",
      news_note: "Release notes are written in Portuguese.",
      news_highlights: "Highlights", news_view: "View release", news_pre: "Pre-release", news_all: "See all release notes",
      current_version: "Current version", see_all: "See all highlights",
      footer_text: "VerticeLab is an open source product of HadesTech.", footer_license: "MIT license",
      notes_title: "Release notes",
      notes_sub: "Generated automatically from the repository CHANGELOG, on each release.",
      notes_home: "Home", notes_gh: "Releases on GitHub"
    }
  };

  var lang = "en";
  try {
    lang = localStorage.getItem("vl-lang") || ((navigator.language || "").toLowerCase().indexOf("pt") === 0 ? "pt" : "en");
  } catch (e) {
    lang = (navigator.language || "").toLowerCase().indexOf("pt") === 0 ? "pt" : "en";
  }
  if (!T[lang]) lang = "en";

  function t(key) {
    return (T[lang] && T[lang][key]) || T.pt[key] || key;
  }

  function aplicarIdioma() {
    document.documentElement.lang = lang === "pt" ? "pt-BR" : "en";
    var titulo = document.body.getAttribute("data-page") === "notas" ? t("title_notes") : t("title_index");
    document.title = titulo;
    document.querySelectorAll("[data-i18n]").forEach(function (el) {
      el.textContent = t(el.getAttribute("data-i18n"));
    });
    document.querySelectorAll("[data-i18n-html]").forEach(function (el) {
      el.innerHTML = t(el.getAttribute("data-i18n-html"));
    });
    document.querySelectorAll("[data-lang-btn]").forEach(function (b) {
      var ativo = b.getAttribute("data-lang-btn") === lang;
      b.setAttribute("aria-pressed", ativo ? "true" : "false");
    });
    renderNovidades();
  }

  function trocar(novo) {
    lang = novo;
    try { localStorage.setItem("vl-lang", novo); } catch (e) { /* sem armazenamento */ }
    aplicarIdioma();
  }

  /* ---------- Novidades das releases ---------- */

  var cache = null;

  function limpar(texto) {
    return texto
      .replace(/\*\*(.+?)\*\*/g, "$1")
      .replace(/`([^`]+)`/g, "$1")
      .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
      .trim();
  }

  function destaques(corpo) {
    var out = [];
    (corpo || "").split("\n").forEach(function (l) {
      var s = l.trim();
      if (/^[-*] /.test(s) && out.length < 4) out.push(limpar(s.slice(2)));
    });
    return out;
  }

  function data(valor) {
    var m = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(valor || "");
    var d = m ? new Date(Number(m[3]), Number(m[2]) - 1, Number(m[1])) : new Date(valor);
    if (isNaN(d.getTime())) return valor || "";
    try {
      return d.toLocaleDateString(lang === "pt" ? "pt-BR" : "en-US", { day: "2-digit", month: "short", year: "numeric" });
    } catch (e) {
      return valor || "";
    }
  }

  function cartao(r) {
    var art = document.createElement("article");
    art.className = "rel-card";
    var topo = document.createElement("div");
    topo.className = "rel-top";
    var tag = document.createElement("span");
    tag.className = "rel-tag";
    tag.textContent = r.tag;
    topo.appendChild(tag);
    if (r.pre) {
      var pre = document.createElement("span");
      pre.className = "rel-pre";
      pre.textContent = t("news_pre");
      topo.appendChild(pre);
    }
    var dt = document.createElement("time");
    dt.className = "rel-data";
    dt.textContent = data(r.data);
    dt.setAttribute("datetime", r.data || "");
    topo.appendChild(dt);
    art.appendChild(topo);
    var h = document.createElement("h3");
    h.textContent = r.nome || r.tag;
    art.appendChild(h);
    if (r.itens.length) {
      var sub = document.createElement("p");
      sub.className = "rel-sub";
      sub.textContent = t("news_highlights");
      art.appendChild(sub);
      var ul = document.createElement("ul");
      r.itens.forEach(function (i) {
        var li = document.createElement("li");
        li.textContent = i;
        ul.appendChild(li);
      });
      art.appendChild(ul);
    }
    if (r.link) {
      var a = document.createElement("a");
      a.className = "rel-link";
      a.href = r.link;
      a.target = "_blank";
      a.rel = "noopener";
      a.textContent = t("news_view") + " →";
      art.appendChild(a);
    }
    return art;
  }

  function doGithub(json) {
    return json
      .filter(function (r) { return !r.draft; })
      .map(function (r) {
        return {
          tag: r.tag_name,
          nome: r.name && r.name !== r.tag_name ? r.name : "",
          data: r.published_at,
          pre: !!r.prerelease,
          link: r.html_url,
          itens: destaques(r.body)
        };
      });
  }

  function doFallback() {
    var el = document.getElementById("fallback-versoes");
    if (!el) return [];
    try {
      return JSON.parse(el.textContent).map(function (v) {
        return { tag: v.titulo, nome: "", data: v.data || "", pre: false, link: "", itens: v.destaques || [] };
      });
    } catch (e) {
      return [];
    }
  }

  function renderLista(lista, aviso) {
    var box = document.getElementById("cards");
    var msg = document.getElementById("news-msg");
    if (!box) return;
    box.innerHTML = "";
    lista.slice(0, 6).forEach(function (r) { box.appendChild(cartao(r)); });
    if (msg) msg.textContent = aviso || t("news_note");
  }

  function renderNovidades() {
    var box = document.getElementById("cards");
    if (!box) return;
    if (cache) {
      renderLista(cache.lista, cache.erro ? t("news_error") : t("news_note"));
      return;
    }
    var msg = document.getElementById("news-msg");
    if (msg) msg.textContent = t("news_loading");
    fetch(API, { headers: { Accept: "application/vnd.github+json" } })
      .then(function (r) {
        if (!r.ok) throw new Error("HTTP " + r.status);
        return r.json();
      })
      .then(function (json) {
        var lista = doGithub(json);
        if (!lista.length) throw new Error("vazio");
        cache = { lista: lista, erro: false };
        renderLista(lista, t("news_note"));
      })
      .catch(function () {
        var lista = doFallback();
        cache = { lista: lista, erro: true };
        renderLista(lista, t("news_error"));
      });
  }

  /* ---------- Início ---------- */

  function ligar() {
    document.querySelectorAll("[data-lang-btn]").forEach(function (b) {
      b.addEventListener("click", function () { trocar(b.getAttribute("data-lang-btn")); });
    });
    aplicarIdioma();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", ligar);
  } else {
    ligar();
  }
})();
