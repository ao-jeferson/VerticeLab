# VerticeLab — front novo (Fase 1+2)

Fundação Svelte com tela inicial Casa, rotas Início/Apps/Loja/Alertas/Mais, detalhe de app preparado, tema claro/escuro, motor de temas encapsulados e papel de parede trocável.

## Rodar

```bash
npm install
npm run dev    # proxy /api para http://127.0.0.1:8000
npm test
npm run build
```

Em produção (Docker), a raiz `/` serve este front compilado: o `app/Dockerfile` roda `npm ci && npm run build` num estágio Node e copia o `dist` para a imagem. O front antigo em `app/static/index.html` continua acessível em `/legado` e não foi apagado. Este front consome as APIs reais do FastAPI; onde não há API (backup/Kopia, drift/commit por app), mostra estado vazio honesto.

## Temas prontos

Em **Mais → Temas prontos**, toque num tema para aplicar: Casa Escuro, GitOps Escuro, Operação Escuro, Claro Carro, Aparência e Papel de Parede, Mobile Claro Carro e Mobile GitOps Claro. Os pacotes canônicos ficam em `themes/packages/<id>/` com `theme.json`, `tokens.css`, `preview.svg` e `README.md`. Papéis de parede genéricos ficam em `themes/wallpapers/` e `frontend/public/wallpapers/`; nenhuma foto pessoal é versionada. Importar um `theme.json` valida tokens contra a lista permitida e recusa JavaScript/valores inseguros.
