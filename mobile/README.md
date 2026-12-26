# App Android (Flutter)

Esqueleto do app Android do VerticeLab. Usa a mesma API do backend que o painel web (PWA) usa.
Nenhuma regra de negócio fica aqui: o app só chama a API e mostra o resultado.

## O que tem agora

- Entrada com endereço do servidor (IP direto, ex.: `192.168.0.10:8080`), usuário e senha.
- Sessão salva no aparelho (cookie `vl_session` da API), para não pedir login a cada abertura.
- Início: CPU, memória, disco, tempo ligado e temperatura, atualizados a cada 5 s.
- Apps: lista com estado (rodando ou parado). Administrador liga, reinicia ou desliga.
- Ajustes: usuário, papel, servidor e saída.

## O que falta para ficar igual ao site

Ver a lista na descrição do PR. Em resumo: Loja, Arquivos, Histórico, Operação (logs, terminal),
Aparência, UI Kit, widgets do Início, backups, atualizações, alertas e configurações de administração.
Cada tela entra em `lib/screens/` e na barra em `lib/screens/home_shell.dart`.

## Como rodar

Precisa do Flutter 3.24 ou mais novo e do Android SDK.

```sh
cd mobile
flutter pub get
flutter analyze
flutter test
flutter run            # com um aparelho ou emulador ligado
flutter build apk      # gera build/app/outputs/flutter-apk/app-release.apk
```

O servidor usa http na rede local, por isso o manifesto liga `usesCleartextTraffic`. Não exponha o
painel por http na internet.

## Regras

- Rota nova da API nasce fechada para o usuário comum: confira `app/access.py` antes de chamá-la
  de uma tela que todos veem (ver `/permissoes-da-api.md` na memória do projeto).
- Telas de administrador usam `session.isAdmin` para esconder ações. A API continua sendo quem decide.
- Sem segredo no código: o endereço e o cookie ficam só no `SharedPreferences` do aparelho.
