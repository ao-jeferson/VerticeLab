// ignore_for_file: deprecated_member_use
// Material ainda é o pacote usado pelo app; o aviso de análise vem da versão do SDK do CI.
import 'package:flutter/material.dart';

import 'apps_filter.dart';
import 'loja.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import 'api.dart';
import 'server.dart';

void main() => runApp(const VerticeApp());

class VerticeApp extends StatelessWidget {
  const VerticeApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'VerticeLab',
      theme: ThemeData(colorSchemeSeed: const Color(0xFF2563EB), useMaterial3: true),
      home: const EntryPage(),
    );
  }
}

const _storage = FlutterSecureStorage();
const _keyServer = 'vl_server';
const _keySession = 'vl_session_token';

/// Abre direto a lista se já houver sessão guardada; senão, a tela de entrada.
class EntryPage extends StatefulWidget {
  const EntryPage({super.key});

  @override
  State<EntryPage> createState() => _EntryPageState();
}

class _EntryPageState extends State<EntryPage> {
  Future<VerticeApi?>? _restore;

  @override
  void initState() {
    super.initState();
    _restore = _loadSaved();
  }

  Future<VerticeApi?> _loadSaved() async {
    final server = await _storage.read(key: _keyServer);
    final token = await _storage.read(key: _keySession);
    if (server == null || token == null) return null;
    return VerticeApi(parseServerAddress(server), session: token);
  }

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<VerticeApi?>(
      future: _restore,
      builder: (context, snap) {
        if (snap.connectionState != ConnectionState.done) {
          return const Scaffold(body: Center(child: CircularProgressIndicator()));
        }
        final api = snap.data;
        return api == null ? const LoginPage() : AppsPage(api: api);
      },
    );
  }
}

class LoginPage extends StatefulWidget {
  const LoginPage({super.key});

  @override
  State<LoginPage> createState() => _LoginPageState();
}

class _LoginPageState extends State<LoginPage> {
  final _server = TextEditingController();
  final _user = TextEditingController();
  final _password = TextEditingController();
  bool _busy = false;
  String? _error;
  bool _insecure = false;
  // Segundo fator: o pedido pendente fica só na memória, nunca no armazenamento seguro.
  String? _pending;
  final _code = TextEditingController();
  VerticeApi? _apiPending;

  @override
  void initState() {
    super.initState();
    _server.addListener(() {
      try {
        setState(() => _insecure = parseServerAddress(_server.text).insecure);
      } on FormatException {
        setState(() => _insecure = false);
      }
    });
  }

  Future<void> _enter() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final address = parseServerAddress(_server.text);
      final api = VerticeApi(address);
      final result = await api.login(_user.text.trim(), _password.text);
      if (result.pending != null) {
        // Senha certa: falta o código do app. A senha não fica guardada.
        setState(() {
          _pending = result.pending;
          _apiPending = api;
          _password.clear();
        });
        return;
      }
      await _finish(address, result.token!);
    } on FormatException catch (e) {
      setState(() => _error = e.message);
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    } catch (_) {
      setState(() => _error = 'Não deu para falar com o servidor. Confira o endereço e a rede.');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _finish(ServerAddress address, String token) async {
    await _storage.write(key: _keyServer, value: address.base.toString());
    await _storage.write(key: _keySession, value: token);
    if (!mounted) return;
    Navigator.of(context).pushReplacement(
      MaterialPageRoute(builder: (_) => AppsPage(api: VerticeApi(address, session: token))),
    );
  }

  Future<void> _sendCode() async {
    final api = _apiPending;
    final pending = _pending;
    if (api == null || pending == null) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final token = await api.loginTotp(pending, _code.text);
      await _finish(api.server, token);
    } on ApiException catch (e) {
      setState(() {
        _error = e.message;
        // Pedido expirado ou usado: volta ao início, para entrar de novo com a senha.
        if (e.status == 401) {
          _pending = null;
          _apiPending = null;
          _code.clear();
        }
      });
    } catch (_) {
      setState(() => _error = 'Não deu para falar com o servidor. Confira o endereço e a rede.');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _backToStart() {
    setState(() {
      _pending = null;
      _apiPending = null;
      _code.clear();
      _error = null;
    });
  }

  @override
  void dispose() {
    _server.dispose();
    _user.dispose();
    _password.dispose();
    _code.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    if (_pending != null) {
      return Scaffold(
        appBar: AppBar(title: const Text('Segundo fator')),
        body: Padding(
          padding: const EdgeInsets.all(16),
          child: ListView(
            children: [
              const Text('Digite o código de 6 dígitos do seu app de autenticação. Também vale um código de recuperação.'),
              const SizedBox(height: 12),
              TextField(
                controller: _code,
                keyboardType: TextInputType.number,
                autocorrect: false,
                decoration: const InputDecoration(labelText: 'Código'),
              ),
              const SizedBox(height: 16),
              if (_error != null) Text(_error!, style: const TextStyle(color: Colors.red)),
              const SizedBox(height: 8),
              FilledButton(
                onPressed: _busy ? null : _sendCode,
                child: Text(_busy ? 'Confirmando…' : 'Confirmar'),
              ),
              TextButton(onPressed: _busy ? null : _backToStart, child: const Text('Voltar')),
            ],
          ),
        ),
      );
    }
    return Scaffold(
      appBar: AppBar(title: const Text('Entrar no VerticeLab')),
      body: Padding(
        padding: const EdgeInsets.all(16),
        child: ListView(
          children: [
            TextField(
              controller: _server,
              keyboardType: TextInputType.url,
              decoration: const InputDecoration(
                labelText: 'Endereço do servidor',
                hintText: '192.168.0.10:8000 ou seu domínio',
              ),
            ),
            if (_insecure)
              const Padding(
                padding: EdgeInsets.only(top: 8),
                child: Text(
                  'Atenção: esta conexão é http, sem criptografia. Use-a só na sua rede local.',
                  style: TextStyle(color: Colors.orange),
                ),
              ),
            const SizedBox(height: 12),
            TextField(
              controller: _user,
              autocorrect: false,
              decoration: const InputDecoration(labelText: 'Usuário'),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: _password,
              obscureText: true,
              decoration: const InputDecoration(labelText: 'Senha'),
            ),
            const SizedBox(height: 16),
            if (_error != null) Text(_error!, style: const TextStyle(color: Colors.red)),
            const SizedBox(height: 8),
            FilledButton(
              onPressed: _busy ? null : _enter,
              child: Text(_busy ? 'Entrando…' : 'Entrar'),
            ),
          ],
        ),
      ),
    );
  }
}

class AppsPage extends StatefulWidget {
  final VerticeApi api;
  const AppsPage({super.key, required this.api});

  @override
  State<AppsPage> createState() => _AppsPageState();
}

class _AppsPageState extends State<AppsPage> {
  late Future<List<AppItem>> _apps;
  String _query = '';

  @override
  void initState() {
    super.initState();
    _apps = widget.api.apps();
  }

  Future<void> _signOut() async {
    await _storage.delete(key: _keySession);
    if (!mounted) return;
    Navigator.of(context).pushAndRemoveUntil(
      MaterialPageRoute(builder: (_) => const LoginPage()),
      (_) => false,
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Apps'),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).push(
              MaterialPageRoute(builder: (_) => HostStatusPage(api: widget.api)),
            ),
            child: const Text('Servidor'),
          ),
          TextButton(
            onPressed: () => Navigator.of(context).push(
              MaterialPageRoute(builder: (_) => AlertsPage(api: widget.api)),
            ),
            child: const Text('Alertas'),
          ),
                    TextButton(onPressed: _signOut, child: const Text('Sair')),
        ],
      ),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: () => Navigator.of(context).push(
          MaterialPageRoute(builder: (_) => CatalogPage(api: widget.api)),
        ).then((_) => setState(() => _apps = widget.api.apps())),
        icon: const Icon(Icons.add),
        label: const Text('Instalar app'),
      ),
      body: FutureBuilder<List<AppItem>>(
        future: _apps,
        builder: (context, snap) {
          if (snap.connectionState != ConnectionState.done) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snap.hasError) {
            final error = snap.error;
            final expired = error is ApiException && error.status == 401;
            return Center(
              child: Padding(
                padding: const EdgeInsets.all(24),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(
                      error is ApiException ? error.message : 'Não deu para carregar os apps.',
                      textAlign: TextAlign.center,
                    ),
                    if (expired) ...[
                      const SizedBox(height: 16),
                      FilledButton(onPressed: _signOut, child: const Text('Entrar de novo')),
                    ],
                  ],
                ),
              ),
            );
          }
          final all = snap.data ?? const [];
          if (all.isEmpty) {
            return const Center(child: Text('Nenhum app encontrado.'));
          }
          final items = filterApps(all, _query, (a) => a.name, (a) => a.image ?? a.source);
          return Column(
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(12, 8, 12, 4),
                child: TextField(
                  decoration: const InputDecoration(
                    labelText: 'Buscar app',
                    hintText: 'Nome ou imagem',
                    prefixIcon: Icon(Icons.search),
                    border: OutlineInputBorder(),
                  ),
                  onChanged: (v) => setState(() => _query = v),
                ),
              ),
              Expanded(
                child: items.isEmpty
                    ? Center(child: Text('Nenhum app com "${_query.trim()}".'))
                    : ListView.separated(
                        itemCount: items.length,
                        separatorBuilder: (_, __) => const Divider(height: 1),
                        itemBuilder: (context, i) => _appTile(context, items[i]),
                      ),
              ),
            ],
          );
        },
      ),
    );
  }

  Widget _appTile(BuildContext context, AppItem app) {
    return ListTile(
      title: Text(app.name),
      subtitle: Text(app.image ?? app.source),
      trailing: Text(
        app.running ? 'rodando' : 'parado',
        style: TextStyle(color: app.running ? Colors.green : Colors.grey),
      ),
      onTap: () => Navigator.of(context).push(
        MaterialPageRoute(builder: (_) => AppDetailPage(api: widget.api, app: app)),
      ).then((_) => setState(() => _apps = widget.api.apps())),
    );
  }
}

/// Ações de um app. Iniciar é direto; parar e reiniciar pedem confirmação, porque derrubam o serviço.
class AppDetailPage extends StatefulWidget {
  final VerticeApi api;
  final AppItem app;
  const AppDetailPage({super.key, required this.api, required this.app});

  @override
  State<AppDetailPage> createState() => _AppDetailPageState();
}

class _AppDetailPageState extends State<AppDetailPage> {
  bool _busy = false;
  String? _message;
  String? _error;
  late bool _running = widget.app.running;

  static const _labels = {
    'start': 'Iniciar',
    'stop': 'Parar',
    'restart': 'Reiniciar',
  };

  Future<void> _run(String action) async {
    if (action != 'start') {
      final ok = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: Text('${_labels[action]} ${widget.app.name}?'),
          content: Text(action == 'stop'
              ? 'O app vai ficar fora do ar até você iniciá-lo de novo.'
              : 'O app vai ficar fora do ar por alguns instantes enquanto reinicia.'),
          actions: [
            TextButton(onPressed: () => Navigator.of(ctx).pop(false), child: const Text('Cancelar')),
            FilledButton(onPressed: () => Navigator.of(ctx).pop(true), child: Text(_labels[action]!)),
          ],
        ),
      );
      if (ok != true) return;
    }
    setState(() {
      _busy = true;
      _message = null;
      _error = null;
    });
    try {
      final message = await widget.api.appAction(widget.app.name, action);
      setState(() {
        _message = message;
        if (action == 'stop') _running = false;
        if (action == 'start' || action == 'restart') _running = true;
      });
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    } catch (_) {
      setState(() => _error = 'Não deu para falar com o servidor. Confira a rede.');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(widget.app.name)),
      body: Padding(
        padding: const EdgeInsets.all(16),
        child: ListView(
          children: [
            Text(_running ? 'Rodando' : 'Parado', style: TextStyle(color: _running ? Colors.green : Colors.grey)),
            const SizedBox(height: 16),
            if (!_running)
              FilledButton(
                onPressed: _busy ? null : () => _run('start'),
                child: const Text('Iniciar'),
              ),
            if (_running) ...[
              OutlinedButton(
                onPressed: _busy ? null : () => _run('restart'),
                child: const Text('Reiniciar'),
              ),
              const SizedBox(height: 8),
              OutlinedButton(
                style: OutlinedButton.styleFrom(foregroundColor: Colors.red),
                onPressed: _busy ? null : () => _run('stop'),
                child: const Text('Parar'),
              ),
            ],
            const SizedBox(height: 16),
            _AddressSection(api: widget.api, name: widget.app.name),
            const SizedBox(height: 16),
            OutlinedButton(
              onPressed: () => Navigator.of(context).push(
                MaterialPageRoute(builder: (_) => AppLogsPage(api: widget.api, name: widget.app.name)),
              ),
              child: const Text('Ver logs'),
            ),
            const SizedBox(height: 8),
            OutlinedButton(
              onPressed: () => Navigator.of(context).push(
                MaterialPageRoute(builder: (_) => AppVersionsPage(api: widget.api, name: widget.app.name)),
              ),
              child: const Text('Ver versões'),
            ),
            const SizedBox(height: 16),
            if (_busy) const Center(child: CircularProgressIndicator()),
            if (_message != null) Text(_message!),
            if (_error != null) Text(_error!, style: const TextStyle(color: Colors.red)),
          ],
        ),
      ),
    );
  }
}


/// Endereço no domínio. Só leitura: mostra o resultado do teste que o servidor já faz.
class _AddressSection extends StatefulWidget {
  final VerticeApi api;
  final String name;
  const _AddressSection({required this.api, required this.name});

  @override
  State<_AddressSection> createState() => _AddressSectionState();
}

class _AddressSectionState extends State<_AddressSection> {
  late Future<AppAddress> _address = widget.api.appAddress(widget.name);

  String _label(AppAddress a) {
    switch (a.state) {
      case 'ok':
        return 'Endereço no ar: ${a.url}';
      case 'wrong':
        return 'Endereço com problema: ${a.message}';
      case 'none':
        return 'Este app não tem endereço no domínio.';
      default:
        return 'Não foi possível confirmar o endereço agora.';
    }
  }

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<AppAddress>(
      future: _address,
      builder: (context, snap) {
        if (snap.connectionState != ConnectionState.done) {
          return const Text('Testando o endereço…');
        }
        if (snap.hasError) {
          final error = snap.error;
          // Quem não é admin não vê o endereço; o resto mostra o motivo sem travar a tela.
          final text = error is ApiException && error.status == 403
              ? 'Endereço: só o administrador vê.'
              : (error is ApiException ? error.message : 'Não deu para testar o endereço agora.');
          return Text(text);
        }
        return Text(_label(snap.data!));
      },
    );
  }
}


/// Logs de um container do app. O usuário escolhe o container entre os do app (não casa pelo nome).
class AppLogsPage extends StatefulWidget {
  final VerticeApi api;
  final String name;
  const AppLogsPage({super.key, required this.api, required this.name});

  @override
  State<AppLogsPage> createState() => _AppLogsPageState();
}

class _AppLogsPageState extends State<AppLogsPage> {
  late Future<List<AppContainer>> _containers = widget.api.appContainers(widget.name);
  String? _selected;
  Future<String>? _logs;

  void _pick(String container) {
    setState(() {
      _selected = container;
      _logs = widget.api.appLogs(container);
    });
  }

  void _reloadLogs() {
    final current = _selected;
    if (current != null) _pick(current);
  }

  void _retryContainers() {
    setState(() {
      _containers = widget.api.appContainers(widget.name);
      _selected = null;
      _logs = null;
    });
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Text('Logs de ${widget.name}'),
        actions: [
          if (_selected != null) TextButton(onPressed: _reloadLogs, child: const Text('Atualizar')),
        ],
      ),
      body: FutureBuilder<List<AppContainer>>(
        future: _containers,
        builder: (context, snap) {
          if (snap.connectionState != ConnectionState.done) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snap.hasError) {
            final error = snap.error;
            return _ErrorBox(
              message: error is ApiException ? error.message : 'Não deu para listar os containers agora.',
              onRetry: _retryContainers,
            );
          }
          final containers = snap.data ?? const [];
          if (containers.isEmpty) {
            return const Center(child: Text('Este app não tem containers no Docker agora.'));
          }
          // Sem escolha ainda: abre o container com o nome do app, ou o primeiro da lista.
          if (_selected == null) {
            final first = containers.firstWhere(
              (c) => c.name == widget.name,
              orElse: () => containers.first,
            );
            WidgetsBinding.instance.addPostFrameCallback((_) {
              if (mounted && _selected == null) _pick(first.name);
            });
            return const Center(child: CircularProgressIndicator());
          }
          return Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(12, 12, 12, 0),
                child: DropdownButton<String>(
                  isExpanded: true,
                  value: _selected,
                  items: [
                    for (final c in containers)
                      DropdownMenuItem(
                        value: c.name,
                        child: Text('${c.name} · ${c.role} · ${c.status}', overflow: TextOverflow.ellipsis),
                      ),
                  ],
                  onChanged: (v) {
                    if (v != null && v != _selected) _pick(v);
                  },
                ),
              ),
              Expanded(child: _LogsBody(logs: _logs, onRetry: _reloadLogs)),
            ],
          );
        },
      ),
    );
  }
}

class _LogsBody extends StatelessWidget {
  final Future<String>? logs;
  final VoidCallback onRetry;
  const _LogsBody({required this.logs, required this.onRetry});

  @override
  Widget build(BuildContext context) {
    if (logs == null) return const SizedBox.shrink();
    return FutureBuilder<String>(
      future: logs,
      builder: (context, snap) {
        if (snap.connectionState != ConnectionState.done) {
          return const Center(child: CircularProgressIndicator());
        }
        if (snap.hasError) {
          final error = snap.error;
          return _ErrorBox(
            message: error is ApiException ? error.message : 'Não deu para ler os logs agora.',
            onRetry: onRetry,
          );
        }
        final text = snap.data!.trim();
        if (text.isEmpty) {
          return const Center(child: Text('Sem linhas de log ainda.'));
        }
        return SingleChildScrollView(
          padding: const EdgeInsets.all(12),
          child: SelectableText(text, style: const TextStyle(fontFamily: 'monospace', fontSize: 12)),
        );
      },
    );
  }
}

/// Erro discreto com "Tentar de novo".
class _ErrorBox extends StatelessWidget {
  final String message;
  final VoidCallback onRetry;
  const _ErrorBox({required this.message, required this.onRetry});

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(message, textAlign: TextAlign.center),
            const SizedBox(height: 12),
            OutlinedButton(onPressed: onRetry, child: const Text('Tentar de novo')),
          ],
        ),
      ),
    );
  }
}


/// Versões do app (Git). Só leitura: nada de aplicar ou voltar daqui.
class AppVersionsPage extends StatefulWidget {
  final VerticeApi api;
  final String name;
  const AppVersionsPage({super.key, required this.api, required this.name});

  @override
  State<AppVersionsPage> createState() => _AppVersionsPageState();
}

class _AppVersionsPageState extends State<AppVersionsPage> {
  late Future<List<AppVersion>> _versions = widget.api.appVersions(widget.name);

  String? _notice;

  Future<void> _confirmAndApply(AppVersion v) async {
    final sure = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Trocar para esta versão?'),
        content: Text(
          '${v.subject.isEmpty ? 'Versão de ${v.at}' : v.subject}\n\n'
          'O que muda: ${widget.name} passa a usar o compose desta versão e o Komodo é atualizado. '
          'A versão atual continua no histórico do Git, então dá para voltar depois.\n\n'
          'Os dados que estão só dentro do container podem ser apagados. Se o servidor avisar, '
          'você confirma antes.',
        ),
        actions: [
          TextButton(onPressed: () => Navigator.of(ctx).pop(false), child: const Text('Cancelar')),
          FilledButton(onPressed: () => Navigator.of(ctx).pop(true), child: const Text('Trocar versão')),
        ],
      ),
    );
    if (sure != true) return;
    await _apply(v, acceptDataLoss: false);
  }

  Future<void> _apply(AppVersion v, {required bool acceptDataLoss}) async {
    try {
      final message = await widget.api.applyVersion(widget.name, v.sha, acceptDataLoss: acceptDataLoss);
      setState(() {
        _notice = message;
        _versions = widget.api.appVersions(widget.name);
      });
    } on ApiException catch (e) {
      if (e.status == 409 && !acceptDataLoss && mounted) {
        final again = await showDialog<bool>(
          context: context,
          builder: (ctx) => AlertDialog(
            title: const Text('Confirmar com risco de dados'),
            content: Text('${e.message}\n\nSe continuar, os dados podem não aparecer ou ser apagados.'),
            actions: [
              TextButton(onPressed: () => Navigator.of(ctx).pop(false), child: const Text('Cancelar')),
              FilledButton(onPressed: () => Navigator.of(ctx).pop(true), child: const Text('Confirmar mesmo assim')),
            ],
          ),
        );
        if (again == true) await _apply(v, acceptDataLoss: true);
        return;
      }
      setState(() => _notice = e.message);
    } catch (_) {
      setState(() => _notice = 'Não deu para falar com o servidor. Confira a rede.');
    }
  }

  String _state(AppVersion v) {
    if (v.current) return 'em uso';
    if (v.pinned) return 'no ar, com imagem fixa';
    return '';
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text('Versões de ${widget.name}')),
      body: Column(
        children: [
          if (_notice != null)
            Padding(
              padding: const EdgeInsets.all(12),
              child: Text(_notice!, style: const TextStyle(fontWeight: FontWeight.w600)),
            ),
          Expanded(child: FutureBuilder<List<AppVersion>>(
        future: _versions,
        builder: (context, snap) {
          if (snap.connectionState != ConnectionState.done) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snap.hasError) {
            final error = snap.error;
            return Padding(
              padding: const EdgeInsets.all(24),
              child: Text(error is ApiException ? error.message : 'Não deu para ler as versões agora.'),
            );
          }
          final items = snap.data ?? const [];
          if (items.isEmpty) {
            return const Center(child: Text('Nenhuma versão encontrada.'));
          }
          return ListView.separated(
            itemCount: items.length,
            separatorBuilder: (_, __) => const Divider(height: 1),
            itemBuilder: (context, i) {
              final v = items[i];
              final state = _state(v);
              return ListTile(
                title: Text(v.subject.isEmpty ? '(sem descrição)' : v.subject),
                subtitle: Text(v.at),
                trailing: state.isEmpty ? null : Text(state, style: const TextStyle(color: Colors.green)),
                onTap: v.current ? null : () => _confirmAndApply(v),
              );
            },
          );
        },
      ),
          ),
        ],
      ),
    );
  }
}


/// Alertas: os que estão acontecendo agora e o histórico recente. Só leitura.
class AlertsPage extends StatefulWidget {
  final VerticeApi api;
  const AlertsPage({super.key, required this.api});

  @override
  State<AlertsPage> createState() => _AlertsPageState();
}

class _AlertsPageState extends State<AlertsPage> {
  late Future<(List<AppAlert>, List<AppAlert>)> _data = _load();

  Future<(List<AppAlert>, List<AppAlert>)> _load() async {
    final now = await widget.api.alertsNow();
    final history = await widget.api.alertHistory();
    return (now, history);
  }

  void _retry() => setState(() => _data = _load());

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Alertas')),
      body: FutureBuilder<(List<AppAlert>, List<AppAlert>)>(
        future: _data,
        builder: (context, snap) {
          if (snap.connectionState != ConnectionState.done) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snap.hasError) {
            final error = snap.error;
            return _ErrorBox(
              message: error is ApiException ? error.message : 'Não deu para ler os alertas agora.',
              onRetry: _retry,
            );
          }
          final (now, history) = snap.data!;
          if (now.isEmpty && history.isEmpty) {
            return const Center(child: Text('Nenhum alerta. Tudo certo por aqui.'));
          }
          return ListView(
            children: [
              _SectionTitle('Agora'),
              if (now.isEmpty)
                const Padding(
                  padding: EdgeInsets.symmetric(horizontal: 16, vertical: 8),
                  child: Text('Nenhum alerta ativo.'),
                )
              else
                for (final a in now) _AlertTile(alert: a),
              _SectionTitle('Histórico recente'),
              if (history.isEmpty)
                const Padding(
                  padding: EdgeInsets.symmetric(horizontal: 16, vertical: 8),
                  child: Text('Sem alertas recentes.'),
                )
              else
                for (final a in history) _AlertTile(alert: a),
            ],
          );
        },
      ),
    );
  }
}

class _SectionTitle extends StatelessWidget {
  final String text;
  const _SectionTitle(this.text);

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 16, 16, 4),
      child: Text(text, style: const TextStyle(fontWeight: FontWeight.bold)),
    );
  }
}

class _AlertTile extends StatelessWidget {
  final AppAlert alert;
  const _AlertTile({required this.alert});

  @override
  Widget build(BuildContext context) {
    return ListTile(
      title: Text(alert.text.isEmpty ? alert.kind : alert.text),
      subtitle: Text(
        '${alert.app.isEmpty ? '' : '${alert.app} · '}desde ${alert.started}'
        '${alert.active ? '' : ' · encerrado em ${alert.ended}'}',
      ),
      trailing: alert.active ? const Text('ativo', style: TextStyle(color: Colors.orange)) : null,
    );
  }
}


/// Situação do servidor: leitura do que a API já mostra no painel. Nada de ação daqui.
class HostStatusPage extends StatefulWidget {
  final VerticeApi api;
  const HostStatusPage({super.key, required this.api});

  @override
  State<HostStatusPage> createState() => _HostStatusPageState();
}

class _HostStatusPageState extends State<HostStatusPage> {
  late Future<HostStatus> _status = widget.api.hostStatus();

  void _retry() => setState(() => _status = widget.api.hostStatus());

  String _pct(double? v) => v == null ? 'sem leitura' : '${v.toStringAsFixed(0)}%';

  String _uptime(int seconds) {
    final d = seconds ~/ 86400;
    final h = (seconds % 86400) ~/ 3600;
    final m = (seconds % 3600) ~/ 60;
    if (d > 0) return '$d d $h h';
    if (h > 0) return '$h h $m min';
    return '$m min';
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Servidor')),
      body: FutureBuilder<HostStatus>(
        future: _status,
        builder: (context, snap) {
          if (snap.connectionState != ConnectionState.done) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snap.hasError) {
            final error = snap.error;
            return _ErrorBox(
              message: error is ApiException ? error.message : 'Não deu para ler a situação agora.',
              onRetry: _retry,
            );
          }
          final h = snap.data!;
          return ListView(
            padding: const EdgeInsets.all(12),
            children: [
              if (h.hostname.isNotEmpty) Text(h.hostname, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 18)),
              const SizedBox(height: 8),
              _row('Tempo ligado', h.uptimeSeconds > 0 ? _uptime(h.uptimeSeconds) : 'sem leitura'),
              _row('CPU', _pct(h.cpuPercent)),
              _row('Carga (1 min)', h.load1m == null ? 'sem leitura' : '${h.load1m} em ${h.cpuCores} núcleos'),
              _row('Temperatura', h.tempC == null ? 'sem leitura' : '${h.tempC!.toStringAsFixed(0)} °C'),
              _row('Memória', h.memTotalGb > 0 ? '${h.memUsedGb} de ${h.memTotalGb} GB' : 'sem leitura'),
              _row('Disco principal', h.diskTotalGb > 0 ? '${h.diskUsedGb} de ${h.diskTotalGb} GB' : 'sem leitura'),
              const SizedBox(height: 12),
              const Text('Só leitura. Para ajustar ou limpar, use o painel no computador.'),
            ],
          );
        },
      ),
    );
  }

  Widget _row(String label, String value) {
    return ListTile(
      dense: true,
      contentPadding: EdgeInsets.zero,
      title: Text(label),
      trailing: Text(value),
    );
  }
}
