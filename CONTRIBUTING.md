# Como contribuir com o VerticeLab

Obrigado por querer ajudar. Este guia explica como rodar o projeto, como propor mudanças e como reportar problemas.

Antes de tudo: falhas de segurança **não** vão para issue pública. Use o canal descrito em [SECURITY.md](SECURITY.md).

## Antes de começar

- Leia o [ROADMAP](docs/ROADMAP.md) e o [TODO](TODO.md) para ver o que já está planejado.
- Para uma mudança grande, abra uma issue de ideia antes de escrever código. Assim evita-se trabalho perdido.

## Rodar local

Backend (Python 3.13):

```bash
pip install -r app/requirements.txt
python -m unittest discover tests
```

Frontend (Node 22):

```bash
cd frontend
npm ci
npm test
npm run build
```

Se você mudou o frontend, rode `npm run build` e inclua a pasta `frontend/dist` no commit. O fluxo de testes do GitHub recusa um PR em que o `dist` não bate com o código.

Testes de ponta a ponta (Playwright, com Docker local): veja [e2e/README.md](e2e/README.md). Eles não tocam em servidores reais.

## Padrão de commit e PR

- Mensagens de commit em português, no imperativo ou no presente, com a primeira linha curta (até cerca de 70 caracteres).
- Um PR trata de uma coisa só. Se ele mistura assuntos, divida.
- Descreva no PR o porquê da mudança, como foi testada e o que ficou de fora.
- Mudança de comportamento da API: confira [docs/ARQUITETURA.md](docs/ARQUITETURA.md) e as regras de permissão em `tests/test_access.py`.
- Nunca envie token, senha, IP interno, domínio pessoal ou arquivo `.env`. Antes de enviar, confira `git status` e o diff.

## Propor um app para a Loja

Apps da Loja vêm do repositório [verticelab-catalogo](https://github.com/ao-jeferson/verticelab-catalogo), não deste. Os critérios de entrada estão em [docs/CRITERIOS.md](docs/CRITERIOS.md) e as fontes em [docs/FONTES_DA_LOJA.md](docs/FONTES_DA_LOJA.md). Para propor um app, use o modelo de issue **Novo app** deste repositório e ela será encaminhada.

## Reportar um bug

Use o modelo **Bug** em Issues. Inclua:

- a versão do VerticeLab (ou o commit);
- o que você fez, o que esperava e o que aconteceu;
- os logs relevantes, sem segredos.

Dúvidas de instalação têm modelo próprio.

## Código de conduta

Ao participar, você concorda com o [Código de Conduta](CODE_OF_CONDUCT.md).

## Licença

Ao contribuir, você concorda que sua contribuição seja distribuída sob a licença [AGPL-3.0](LICENSE) do projeto.
