import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../api/client.dart';

/// Quem está conectado e em qual servidor. Guarda o endereço e o cookie para a próxima abertura do app.
class Session extends ChangeNotifier {
  Session({SharedPreferences? prefs}) : _prefs = prefs;

  static const _keyServer = 'server';
  static const _keyToken = 'session_token';

  SharedPreferences? _prefs;
  ApiClient? _client;
  Map<String, dynamic>? _me;
  bool _ready = false;

  bool get ready => _ready;
  bool get signedIn => _client != null && _me != null;
  ApiClient? get client => _client;
  String get username => (_me?['username'] as String?) ?? '';
  String get role => (_me?['role'] as String?) ?? 'user';
  bool get isAdmin => role == 'admin';
  String? get server => _client?.baseUrl;

  /// Lê a sessão salva. Se o cookie não valer mais, a tela de login aparece.
  Future<void> restore() async {
    _prefs ??= await SharedPreferences.getInstance();
    final server = _prefs!.getString(_keyServer);
    final token = _prefs!.getString(_keyToken);
    if (server != null && token != null) {
      _client = ApiClient(baseUrl: server, sessionToken: token);
      try {
        _me = await _client!.me();
      } catch (_) {
        await _forget();
      }
    }
    _ready = true;
    notifyListeners();
  }

  /// Entra no servidor. Lança [ApiException] com a mensagem da API quando o login falha.
  Future<void> signIn({required String server, required String username, required String password}) async {
    _prefs ??= await SharedPreferences.getInstance();
    final client = ApiClient(baseUrl: server);
    final me = await client.login(username, password);
    _client = client;
    _me = me;
    await _prefs!.setString(_keyServer, client.baseUrl);
    await _prefs!.setString(_keyToken, client.sessionToken!);
    notifyListeners();
  }

  /// Recarrega quem está logado (papel e idioma podem ter mudado no painel).
  Future<void> refreshMe() async {
    if (_client == null) return;
    _me = await _client!.me();
    notifyListeners();
  }

  Future<void> signOut() async {
    try {
      await _client?.logout();
    } catch (_) {
      // Sem rede ou sessão já expirada: apaga a sessão daqui mesmo.
    }
    await _forget();
    notifyListeners();
  }

  Future<void> _forget() async {
    _client?.close();
    _client = null;
    _me = null;
    await _prefs?.remove(_keyToken);
  }
}
