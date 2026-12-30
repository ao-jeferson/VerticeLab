import 'package:flutter/material.dart';

import 'api.dart';

/// Loja de apps no celular. Só instala o que não pede configuração: o resto aponta para o site.
/// Mesmas rotas do site: /api/catalog (lista e detalhe), /api/publish/preview (conferência) e /api/publish.

/// Resultado da conferência: o que o servidor diria antes de instalar.
class InstallCheck {
  final bool needsSite;
  final String reason;
  final List<String> changes;
  const InstallCheck({required this.needsSite, required this.reason, required this.changes});
}

InstallCheck checkFromPreview(Map<String, dynamic> p) {
  final errors = (p['errors'] as List?) ?? const [];
  final risks = (p['risks'] as List?) ?? const [];
  final dataWarning = p['data_warning'];
  final changes = ((p['changes'] as List?) ?? const []).map((e) => e.toString()).toList();
  if (errors.isNotEmpty) {
    return InstallCheck(
      needsSite: true,
      reason: 'Esta instalação precisa de ajustes que o celular não faz. Use o painel no computador.',
      changes: changes,
    );
  }
  if (risks.isNotEmpty) {
    return InstallCheck(
      needsSite: true,
      reason: 'Este app pede acesso amplo ao servidor. Confirme pelo painel no computador.',
      changes: changes,
    );
  }
  if (dataWarning != null) {
    return InstallCheck(
      needsSite: true,
      reason: 'Já existem dados deste app no servidor. Confirme a instalação pelo painel no computador.',
      changes: changes,
    );
  }
  return InstallCheck(needsSite: false, reason: '', changes: changes);
}

class CatalogPage extends StatefulWidget {
  final VerticeApi api;
  const CatalogPage({super.key, required this.api});

  @override
  State<CatalogPage> createState() => _CatalogPageState();
}

class _CatalogPageState extends State<CatalogPage> {
  String _query = '';
  late Future<List<CatalogApp>> _apps = widget.api.catalogApps();

  void _search(String q) {
    setState(() {
      _query = q;
      _apps = widget.api.catalogApps(query: q.trim());
    });
  }

  void _retry() => setState(() => _apps = widget.api.catalogApps(query: _query.trim()));

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Instalar app')),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(12, 8, 12, 4),
            child: TextField(
              decoration: const InputDecoration(
                labelText: 'Buscar na loja',
                prefixIcon: Icon(Icons.search),
                border: OutlineInputBorder(),
              ),
              onSubmitted: _search,
              onChanged: (v) {
                if (v.isEmpty && _query.isNotEmpty) _search('');
              },
            ),
          ),
          Expanded(
            child: FutureBuilder<List<CatalogApp>>(
              future: _apps,
              builder: (context, snap) {
                if (snap.connectionState != ConnectionState.done) {
                  return const Center(child: CircularProgressIndicator());
                }
                if (snap.hasError) {
                  final e = snap.error;
                  return _Msg(
                    text: e is ApiException ? e.message : 'Não deu para carregar a loja agora.',
                    onRetry: _retry,
                  );
                }
                final items = snap.data ?? const [];
                if (items.isEmpty) {
                  return Center(
                    child: Text(_query.trim().isEmpty ? 'A loja está vazia agora.' : 'Nenhum app com "${_query.trim()}".'),
                  );
                }
                return ListView.separated(
                  itemCount: items.length,
                  separatorBuilder: (_, __) => const Divider(height: 1),
                  itemBuilder: (context, i) {
                    final a = items[i];
                    return ListTile(
                      title: Text(a.name),
                      subtitle: Text(a.description, maxLines: 2, overflow: TextOverflow.ellipsis),
                      trailing: a.installed ? const Text('instalado', style: TextStyle(color: Colors.green)) : null,
                      onTap: () => Navigator.of(context).push(
                        MaterialPageRoute(builder: (_) => CatalogAppPage(api: widget.api, app: a)),
                      ),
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

class CatalogAppPage extends StatefulWidget {
  final VerticeApi api;
  final CatalogApp app;
  const CatalogAppPage({super.key, required this.api, required this.app});

  @override
  State<CatalogAppPage> createState() => _CatalogAppPageState();
}

class _CatalogAppPageState extends State<CatalogAppPage> {
  bool _busy = false;
  String? _status;
  InstallCheck? _check;

  Map<String, dynamic> get _request => {
        'app_id': widget.app.id,
        'image': widget.app.image,
        'port': widget.app.port,
        'accept_data_loss': false,
      };

  Future<void> _conferir() async {
    setState(() {
      _busy = true;
      _status = null;
      _check = null;
    });
    try {
      final preview = await widget.api.publishPreview(_request);
      setState(() => _check = checkFromPreview(preview));
    } on ApiException catch (e) {
      setState(() => _status = e.message);
    } catch (_) {
      setState(() => _status = 'Não deu para falar com o servidor. Confira a rede.');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _instalar() async {
    final sure = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text('Instalar ${widget.app.name}?'),
        content: const Text(
          'O app vai para o servidor e fica no ar pelo endereço do domínio. '
          'Dá para parar ou remover depois, na tela do app.',
        ),
        actions: [
          TextButton(onPressed: () => Navigator.of(ctx).pop(false), child: const Text('Cancelar')),
          FilledButton(onPressed: () => Navigator.of(ctx).pop(true), child: const Text('Instalar')),
        ],
      ),
    );
    if (sure != true) return;
    setState(() {
      _busy = true;
      _status = 'Instalando… isso pode levar alguns minutos. Não feche a tela.';
    });
    try {
      final message = await widget.api.publish(_request);
      setState(() => _status = message);
    } on ApiException catch (e) {
      setState(() => _status = e.message);
    } catch (_) {
      setState(() => _status = 'A instalação não terminou por falta de resposta. Confira a lista de apps antes de tentar de novo.');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final a = widget.app;
    final check = _check;
    return Scaffold(
      appBar: AppBar(title: Text(a.name)),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Text(a.description),
          const SizedBox(height: 12),
          Text('Imagem: ${a.image}', style: const TextStyle(fontSize: 12)),
          Text('Porta: ${a.port}', style: const TextStyle(fontSize: 12)),
          const SizedBox(height: 16),
          if (a.installed)
            const Text('Este app já está instalado. Veja e controle na tela do app.')
          else ...[
            if (check == null)
              FilledButton(
                onPressed: _busy ? null : _conferir,
                child: const Text('Conferir instalação'),
              ),
            if (check != null && check.needsSite) ...[
              Text(check.reason),
              const SizedBox(height: 8),
              const Text('Esta instalação não pode ser feita pelo celular.'),
            ],
            if (check != null && !check.needsSite) ...[
              const Text('O que vai acontecer:'),
              for (final c in check.changes) Text('• $c'),
              const SizedBox(height: 12),
              FilledButton(
                onPressed: _busy ? null : _instalar,
                child: const Text('Instalar'),
              ),
            ],
          ],
          const SizedBox(height: 16),
          if (_busy) const Center(child: CircularProgressIndicator()),
          if (_status != null) Text(_status!),
        ],
      ),
    );
  }
}

class _Msg extends StatelessWidget {
  final String text;
  final VoidCallback onRetry;
  const _Msg({required this.text, required this.onRetry});

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(text, textAlign: TextAlign.center),
            const SizedBox(height: 12),
            OutlinedButton(onPressed: onRetry, child: const Text('Tentar de novo')),
          ],
        ),
      ),
    );
  }
}
