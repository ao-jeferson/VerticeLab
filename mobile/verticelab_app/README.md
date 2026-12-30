# App VerticeLab (primeiro corte)

Lista os apps do servidor com o estado (rodando ou parado), usando a mesma API do painel.

- Entrada: endereço do servidor (IP ou domínio), usuário e senha. O app guarda só o token de sessão, no armazenamento seguro do aparelho.
- Acesso por IP usa http, sem criptografia. A tela avisa quando a conexão não é criptografada.
- Contas com 2FA ainda não entram pelo app; use o painel web.
- Só leitura. Ações nos apps ficam para as próximas entregas.

## Build
- CI: `.github/workflows/flutter-app.yml` roda os testes e gera o APK de depuração (artifact).
- Local: `flutter pub get && flutter test && flutter build apk --debug`. A pasta `android/` é gerada pelo CI, com `flutter create`.

## Fora deste corte
- Publicação em loja e assinatura de release: com o Jeferson.
- Ações (iniciar, parar, atualizar) e 2FA no app.
