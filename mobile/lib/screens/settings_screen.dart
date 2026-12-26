import 'package:flutter/material.dart';

import '../state/session.dart';

/// Ajustes: quem está conectado, em qual servidor, e saída.
class SettingsScreen extends StatelessWidget {
  const SettingsScreen({super.key, required this.session});

  final Session session;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Ajustes')),
      body: ListView(
        children: [
          ListTile(leading: const Icon(Icons.person_outline), title: const Text('Usuário'), subtitle: Text(session.username)),
          ListTile(
            leading: const Icon(Icons.admin_panel_settings_outlined),
            title: const Text('Papel'),
            subtitle: Text(session.isAdmin ? 'Administrador' : 'Usuário'),
          ),
          ListTile(leading: const Icon(Icons.dns_outlined), title: const Text('Servidor'), subtitle: Text(session.server ?? '-')),
          const Divider(),
          ListTile(
            leading: const Icon(Icons.logout),
            title: const Text('Sair'),
            onTap: () => session.signOut(),
          ),
        ],
      ),
    );
  }
}
