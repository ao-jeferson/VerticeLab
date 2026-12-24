# VerticeLab — checklist de abertura pública e melhorias

Data: 24/12/2026
Tese: **“Cosmos-like experience, GitOps-native underneath.”**
Experiência integrada de dashboard e loja, mas o repositório Git é a fonte da verdade.

## 1. Antes de abrir o repositório

### Segurança — bloqueante
- [ ] Tirar o `komodo-mongo` da rede `proxy`; banco só na rede interna da stack.
- [ ] Fixar versões de todas as imagens; eliminar `latest` de cloudflared, Komodo, Kopia e demais serviços.
- [ ] Desligar o dashboard inseguro do Traefik (`insecure: true`).
- [ ] Remover `--insecure` do Kopia ou documentar por que ele só pode rodar atrás de autenticação forte.
- [ ] Exigir Cloudflare Access, ou autenticação equivalente, nas rotas administrativas: VerticeLab, Komodo, Traefik e Kopia.
- [ ] Rodar varredura de segredos no histórico inteiro do Git, não só nos arquivos atuais.
- [ ] Confirmar que nenhum `.env`, token, domínio pessoal, IP interno ou dado do homelab real está versionado.
- [ ] Revisar permissões do socket Docker e deixar claro no README que acesso à UI equivale, na prática, a controle do host.
- [ ] Criar `SECURITY.md` com canal privado para reportar vulnerabilidade.

### Prova de que funciona — bloqueante
- [ ] Subir a infra completa numa máquina limpa, de preferência o Dell 5400, seguindo só o README.
- [ ] Validar os parâmetros reais do Komodo para Resource Sync, `RunSync` e `DeployStack` na versão fixada.
- [ ] Publicar um app descartável pela Loja: gerar compose, commitar, push, webhook, Komodo sobe a stack e a rota `<app>.dominio` responde.
- [ ] Remover esse app pelo fluxo previsto e confirmar que Git, Komodo e proxy ficam consistentes.
- [ ] Testar reconstrução: apagar uma stack da máquina, sincronizar do Git e confirmar que ela volta.
- [ ] Testar backup e restauração de pelo menos um volume com o Kopia. Backup sem restore testado é esperança, não backup.
- [ ] Registrar tempo de instalação do zero e os pré-requisitos reais: Debian, domínio, Cloudflare Tunnel, GitHub e recursos mínimos.

### Produto e documentação
- [ ] Escolher a licença antes do primeiro post. Decidir se quer permitir uso comercial livre, copyleft ou modelo source-available.
- [ ] README em inglês, curto na primeira tela: problema, tese, screenshot, arquitetura e instalação.
- [ ] Diagrama simples: Loja gera compose → commit no Git → Komodo aplica → Traefik publica `<app>.dominio` → Kopia protege os dados.
- [ ] Tabela honesta de comparação com Cosmos, CasaOS, Runtipi, Sencho, Dockhand/Arcane e Komodo puro.
- [ ] Seção “What VerticeLab is not”: não é Kubernetes, não é PaaS para publicar código, não substitui backup externo, não promete suporte 24/7.
- [ ] `CONTRIBUTING.md`: como rodar local, padrão de commit/PR, como propor app para a loja e como reportar bug.
- [ ] `CODE_OF_CONDUCT.md` simples.
- [ ] Templates de issue: bug, feature, novo app e dúvida de instalação.
- [ ] Roadmap público em três horizontes: agora, próximo, depois. Sem prometer data que não vai cumprir.
- [ ] Issues iniciais pequenas e bem descritas, com etiqueta `good first issue` só onde realmente for simples.
- [ ] Changelog com a primeira versão pública claramente marcada como alpha/protótipo validado, conforme o teste no Dell.

## 2. Melhorias de arquitetura

### Prioridade alta
1. **Contrato de stack versionado**
   - Definir um schema mínimo para cada app: nome, imagem, porta interna, volumes, variáveis, healthcheck, backup e exposição.
   - A Loja gera compose a partir desse contrato; o usuário pode editar o compose depois sem a UI sobrescrever tudo.

2. **Drift visível**
   - Mostrar quando o que roda difere do Git: stack alterada na mão, container parado, imagem divergente ou rota sem stack correspondente.
   - Botão “reconciliar” deve mostrar diff antes de aplicar. Nada de mágica silenciosa.

3. **Atualizações por PR**
   - Renovate abre PR de imagem; merge dispara deploy.
   - Para apps críticos, permitir janela de atualização e rollback pelo commit anterior.

4. **Segredos fora do Git, mas com caminho claro**
   - Começar com `.env` local e `.env.example`.
   - Depois avaliar SOPS/age ou OpenBao para quem quiser GitOps mais sério.
   - A UI nunca deve exibir segredo inteiro depois de salvo.

5. **Backup por app**
   - Cada stack declara volumes e bancos que entram no backup.
   - Mostrar último backup, último restore testado e destino.
   - Separar backup local de cópia fora da máquina.

6. **Healthchecks obrigatórios**
   - App sem healthcheck entra como “não verificado”.
   - Deploy só é sucesso quando o container está saudável ou quando o app declara que não tem healthcheck.

### Prioridade média
7. **Catálogo de apps curado, não infinito**
   - Começar com poucos apps bem testados: Immich, Nextcloud, Paperless, Jellyfin, Vaultwarden, Homepage e Uptime Kuma.
   - Cada app do catálogo precisa de compose testado, volumes, backup e notas de exposição.

8. **Multi-host sem complicar o começo**
   - Primeiro um host excelente.
   - Depois usar Komodo Periphery para Dell, IdeaPad e desktop, com stacks por host no repositório.

9. **Autenticação em camadas**
   - Cloudflare Access na borda para administração.
   - Autenticação própria do VerticeLab para uso local.
   - Futuro: OIDC para apps que suportam, sem tentar virar provedor de identidade completo no início.

10. **Observabilidade simples**
    - CPU, RAM, disco, temperatura, containers parados e último deploy.
    - Alertas só para o que exige ação: disco cheio, backup falhou, stack caiu, certificado/túnel quebrou.

11. **Modo somente leitura**
    - Permitir abrir o dashboard para ver estado sem poder deployar, apagar ou abrir terminal.
    - Terminal web deve ser recurso administrativo, desligável.

12. **Importação do homelab existente**
    - Ferramenta para ler compose existente e gerar stack no padrão VerticeLab.
    - Isso ajuda quem já tem Caronte bagunçado, começando por você.

### Evitar por enquanto
- Kubernetes.
- Loja com centenas de apps não testados.
- Provedor de identidade próprio completo.
- Cluster, alta disponibilidade e promessas enterprise.
- Reescrever tudo em Rust antes de provar o fluxo. A migração pode esperar o produto andar.

## 3. Post no Reddit

### Antes de postar
- [ ] Repositório público, README com screenshot e instalação testada.
- [ ] Pelo menos uma issue boa para contribuidor e uma discussão aberta para feedback.
- [ ] Ler as regras do subreddit escolhido, especialmente autopromoção.
- [ ] Preparar respostas honestas para: “por que não Cosmos?”, “por que não Sencho?”, “por que não só Komodo?”, “qual a licença?” e “isso roda em Raspberry Pi?”.

### Ângulo recomendado
Não vender como produto pronto. Postar como construção pública:

> I wanted a Cosmos/CasaOS-like homelab dashboard, but with Git as the source of truth. So I built VerticeLab: an app store generates Compose stacks, commits them to Git, Komodo deploys them, Traefik exposes `<app>.domain` behind a Cloudflare Tunnel, and Kopia handles backups. It is early and I am looking for criticism and contributors, especially around the Komodo sync flow and stack contract.

### O que pedir no post
- Crítica da arquitetura.
- Teste de instalação em hardware diferente.
- Apps que deveriam entrar no catálogo inicial.
- Colaboradores para documentação, catálogo e validação do Komodo.
- Comparações que você pode ter perdido.

### Depois do post
- [ ] Responder rápido e sem defensiva nas primeiras horas.
- [ ] Transformar críticas válidas em issues públicas.
- [ ] Agradecer quem testar e registrar hardware/resultado.
- [ ] Não prometer feature para ganhar upvote.
- [ ] Publicar um follow-up só quando houver progresso real: primeiro app publicado, restore testado ou primeira contribuição externa.

## 4. Ordem prática sugerida

1. Dell limpo + VerticeLab em paralelo ao Caronte.
2. Corrigir segurança bloqueante.
3. Provar um app descartável ponta a ponta.
4. Testar restore de um volume.
5. Licença, README em inglês, screenshot e diagrama.
6. Issues iniciais e roadmap.
7. Abrir o repositório.
8. Post no Reddit pedindo crítica e colaboradores.
9. Migrar serviços reais do Caronte um por vez, só depois da prova.
