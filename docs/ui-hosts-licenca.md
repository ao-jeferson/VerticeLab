# UI — Hosts, licença e agente (template preenchido)

## 1. Tela e módulo
- Tela: Configurações > Hosts e terminal (nova seção `hosts`), com atalhos no
  menu lateral (grupo Hosts e rede), no Mais do celular v3 e cartões de host
  na Visão Geral.
- Módulo dono: Mais-Configurações. O assunto já existia em Servidor
  (Servidores ligados + terminal SSH); ele muda de casa para ficar junto de
  Rede e domínio, sem duplicar: Servidor deixa de mostrar os dois blocos.
- Mockup: layout operacional denso vigente e celular v3 aprovado; sem mockup
  novo. Vidro/transparência seguem a configuração do tema (`vl-glass`).

## 2. Hierarquia
- Protagonista: lista real de hosts (estado, apps, contêineres, agente
  Periphery com versão e saúde) e o contador de licença (usados/limite).
- Secundário: cadastro por endereço da tailnet com prévia do diff GitOps,
  plano/limite configurável, terminal SSH logo abaixo, na mesma seção.
- Não aparece: passkey, chave, token ou qualquer segredo; endereço fora da
  tailnet no cadastro novo.

## 3. Dados e estados
- Fonte real: `GET /api/hosts` (Rust): Komodo (ListServers, ListStacks,
  ListAllDockerContainers, GetSystemStats, GetPeripheryVersion, GetVersion)
  e o arquivo GitOps `verticelab/hosts.json` do repositório de apps.
- Vazio: sem leitura do Komodo, a tela diz isso e mostra só o cadastro
  versionado; nenhum host, versão ou uso inventado.
- Carregando: Loading discreto. Erro: mensagem do servidor, com tentar de novo.
- Nome/endereço longo quebra com overflow-wrap.

## 4. Mobile
- Mesma seção dentro de Configurações no shell v3; atalho no Mais agrupado
  (Sistema: Hosts e terminal, Rede e domínio, Backup, Atualização).
- Alvos de pelo menos 40 px do shell v3; remover e atualizar agente são
  ações separadas, com confirmação e senha do painel para o agente.

## 5. Desktop
- Menu lateral com grupo próprio: Hosts, Terminal SSH, Rede e domínio perto.
- Busca do Ctrl+K encontra hosts, licença, agente e terminal pelas palavras
  da seção.

## 6. Visual
- Painéis `vl-glass` (transparência e desfoque da configuração), verde só
  para operacional, romã só para ação/seleção, âmbar para limite/atenção.
- Animações discretas (transição de borda/fundo e toque) no celular e no
  desktop, desligadas com `prefers-reduced-motion`.
- Textos novos em pt-BR, inglês e espanhol.

## 7. Segurança de uso
- Cadastro só com endereço da tailnet (100.64.0.0/10, fd7a:115c:a1e0::/48 ou
  nome `*.ts.net`); a passkey do Periphery fica só no host do agente.
- Diff do arquivo GitOps antes de aplicar cadastro e licença.
- Atualizar o agente pede senha, roda comando fixo por SSH na tailnet e o
  rollback é local no host do agente (health conferido lá).

## 8. Prova visual
- [ ] Captura mobile com dados reais
- [ ] Captura desktop com dados reais
- [ ] Comparação com o layout operacional e o celular v3
- [ ] Diferenças restantes nomeadas
- [ ] Dono aprovou no ambiente real (Agamemnon + Orfeu)
