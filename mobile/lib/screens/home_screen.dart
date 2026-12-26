import 'dart:async';

import 'package:flutter/material.dart';

import '../api/client.dart';
import '../state/session.dart';

/// Início: resumo do host (CPU, memória, disco, uptime). Atualiza a cada 5 segundos, como o painel.
class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key, required this.session});

  final Session session;

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  Map<String, dynamic>? _system;
  String? _error;
  Timer? _timer;

  @override
  void initState() {
    super.initState();
    _load();
    _timer = Timer.periodic(const Duration(seconds: 5), (_) => _load());
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  Future<void> _load() async {
    try {
      final data = await widget.session.client!.system();
      if (!mounted) return;
      setState(() {
        _system = data;
        _error = null;
      });
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() => _error = e.message);
    } catch (_) {
      if (!mounted) return;
      setState(() => _error = 'Sem resposta do servidor.');
    }
  }

  @override
  Widget build(BuildContext context) {
    final system = _system;
    return Scaffold(
      appBar: AppBar(
        title: Text(system?['hostname'] as String? ?? 'VerticeLab'),
        actions: [IconButton(onPressed: _load, icon: const Icon(Icons.refresh), tooltip: 'Atualizar')],
      ),
      body: RefreshIndicator(
        onRefresh: _load,
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            if (_error != null)
              Card(
                color: Theme.of(context).colorScheme.errorContainer,
                child: Padding(padding: const EdgeInsets.all(12), child: Text(_error!)),
              ),
            if (system == null && _error == null)
              const Padding(padding: EdgeInsets.all(32), child: Center(child: CircularProgressIndicator())),
            if (system != null) ...[
              _MetricCard(
                icon: Icons.memory,
                title: 'Processador',
                value: '${system['cpu_percent_est'] ?? '-'}%',
                detail: '${system['cpu_model'] ?? ''} · ${system['cpu_cores'] ?? '-'} núcleos',
              ),
              _MetricCard(
                icon: Icons.developer_board,
                title: 'Memória',
                value: '${system['mem_used_gb']} / ${system['mem_total_gb']} GB',
              ),
              _MetricCard(
                icon: Icons.storage,
                title: 'Disco',
                value: '${system['disk_used_gb']} / ${system['disk_total_gb']} GB',
              ),
              _MetricCard(
                icon: Icons.schedule,
                title: 'Tempo ligado',
                value: _uptime(system['uptime_seconds'] as int? ?? 0),
                detail: 'Carga 1 min: ${system['load_1m'] ?? '-'}',
              ),
              if (system['temp_c'] != null)
                _MetricCard(icon: Icons.thermostat, title: 'Temperatura', value: '${system['temp_c']} °C'),
            ],
          ],
        ),
      ),
    );
  }

  static String _uptime(int seconds) {
    final days = seconds ~/ 86400;
    final hours = (seconds % 86400) ~/ 3600;
    final minutes = (seconds % 3600) ~/ 60;
    if (days > 0) return '$days d $hours h';
    if (hours > 0) return '$hours h $minutes min';
    return '$minutes min';
  }
}

class _MetricCard extends StatelessWidget {
  const _MetricCard({required this.icon, required this.title, required this.value, this.detail});

  final IconData icon;
  final String title;
  final String value;
  final String? detail;

  @override
  Widget build(BuildContext context) {
    return Card(
      child: ListTile(
        leading: Icon(icon),
        title: Text(title),
        subtitle: detail == null ? null : Text(detail!),
        trailing: Text(value, style: Theme.of(context).textTheme.titleMedium),
      ),
    );
  }
}
