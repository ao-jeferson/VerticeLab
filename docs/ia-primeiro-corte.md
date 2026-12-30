# IA: primeiro corte (conexão com provedor)

Escolha nossa, reversível: API compatível com OpenAI como caminho principal, e Claude nativo fica para depois (ver ia-integration/proposta.md).

## O que existe
- `backend-rs/src/ai.rs`: lê a configuração e testa a conexão listando os modelos (`GET {URL}/models`).
- Desligado por padrão. Sem `AI_ENABLED=1`, a checagem não chama nenhum provedor.
- Sem rota no painel ainda: nada aparece para o usuário nesta entrega.

## Variáveis (infra/.env)
- `AI_ENABLED=1` liga. Qualquer outro valor deixa desligada.
- `AI_BASE_URL`: ex.: `http://192.168.0.10:1234/v1` (LM Studio) ou `https://api.openai.com/v1`. Precisa de http ou https.
- `AI_PROVIDER`: `openai` (padrão, API compatível com OpenAI) ou `claude` (API nativa da Anthropic: `https://api.anthropic.com/v1`). Com `claude`, os pedidos mandam `anthropic-version` e usam `Authorization: Bearer`. O modelo sai da lista do provedor, não é fixo no código.
- `AI_API_KEY`: opcional para servidores locais.
- `AI_MODEL`: obrigatório para o teste.

## Como ligar e voltar atrás
- Ligar: preencher as variáveis acima e reiniciar o painel.
- Voltar atrás: `AI_ENABLED=0` (ou apagar a linha) e reiniciar.

## Não feito
- Rota de teste no painel e tela de configuração.
- Adaptador nativo de Claude.
- Embeddings e uso de IA nos apps (IA 5 a 8).
