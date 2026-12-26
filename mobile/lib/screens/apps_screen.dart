import 'package:flutter/material.dart';

import '../api/client.dart';
import '../state/session.dart';

/// Apps: lista o que está instalado e mostra se está rodando. Administrador também liga, desliga e reinicia.
class AppsScreen extends StatefulWidget {
  const AppsScreen({super.key, required this.session});

  final Session session;

  @override
  State<AppsScreen> createState() => _AppsScreenState();
}

class _AppsScreenState extends State<AppsScreen> {
  List<Map<String, dynamic>>? _apps;
  String? _error;
  final _busy = <String>{};

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final apps = await widget.session.client!.apps();
      if (!mounted) return;
      setState(() {
        _apps = apps;
        _error = null;
      });
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  Future<void> _act(String name, String action) async {
    setState(() => _busy.add(name));
    try {
      await widget.session.client!.containerAction(name, action);
      await _load();
    } on ApiException catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    } finally {
      if (mounted) setState(() => _busy.remove(name));
    }
  }

  @override
  Widget build(BuildContext context) {
    final apps = _apps;
    final admin = widget.session.isAdmin;
    return Scaffold(
      appBar: AppBar(
        title: const Text('Apps'),
        actions: [IconButton(onPressed: _load, icon: const Icon(Icons.refresh), tooltip: 'Atualizar')],
      ),
      body: RefreshIndicator(
        onRefresh: _load,
        child: apps == null
            ? ListView(children: [
                if (_error != null) Padding(padding: const EdgeInsets.all(16), child: Text(_error!)),
                if (_error == null) const Padding(padding: EdgeInsets.all(32), child: Center(child: CircularProgressIndicator())),
              ])
            : apps.isEmpty
                ? ListView(children: const [Padding(padding: EdgeInsets.all(32), child: Center(child: Text('Nenhum app instalado.')))])
                : ListView.builder(
                    padding: const EdgeInsets.all(12),
                    itemCount: apps.length,
                    itemBuilder: (context, i) {
                      final app = apps[i];
                      final name = app['name'] as String;
                      final running = app['running'] == true;
                      final busy = _busy.contains(name);
                      return Card(
                        child: ListTile(
                          leading: Icon(running ? Icons.check_circle : Icons.pause_circle_outline,
                              color: running ? Colors.green : null),
                          title: Text(name),
                          subtitle: Text(
                            [running ? 'Rodando' : 'Parado', app['image'] as String?]
                                .whereType<String>()
                                .join(' · '),
                            maxLines: 2,
                            overflow: TextOverflow.ellipsis,
                          ),
                          trailing: busy
                              ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2))
                              : (admin ? _menu(name, running) : null),
                        ),
                      );
                    },
                  ),
      ),
    );
  }

  Widget _menu(String name, bool running) {
    return PopupMenuButton<String>(
      tooltip: 'Ações',
      onSelected: (action) => _act(name, action),
      itemBuilder: (_) => [
        if (!running) const PopupMenuItem(value: 'start', child: Text('Ligar')),
        if (running) const PopupMenuItem(value: 'restart', child: Text('Reiniciar')),
        if (running) const PopupMenuItem(value: 'stop', child: Text('Desligar')),
      ],
    );
  }
}
