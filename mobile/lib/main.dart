import 'package:flutter/material.dart';

import 'screens/home_shell.dart';
import 'screens/login_screen.dart';
import 'state/session.dart';

void main() {
  runApp(const VerticeLabApp());
}

class VerticeLabApp extends StatefulWidget {
  const VerticeLabApp({super.key});

  @override
  State<VerticeLabApp> createState() => _VerticeLabAppState();
}

class _VerticeLabAppState extends State<VerticeLabApp> {
  final _session = Session();

  @override
  void initState() {
    super.initState();
    _session.restore();
  }

  @override
  void dispose() {
    _session.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'VerticeLab',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(colorSchemeSeed: const Color(0xFF2F6FED), useMaterial3: true),
      darkTheme: ThemeData(
        colorSchemeSeed: const Color(0xFF2F6FED),
        brightness: Brightness.dark,
        useMaterial3: true,
      ),
      home: ListenableBuilder(
        listenable: _session,
        builder: (context, _) {
          if (!_session.ready) {
            return const Scaffold(body: Center(child: CircularProgressIndicator()));
          }
          if (!_session.signedIn) {
            return LoginScreen(session: _session);
          }
          return HomeShell(session: _session);
        },
      ),
    );
  }
}
