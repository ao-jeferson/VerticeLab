import 'dart:convert';

import 'package:http/http.dart' as http;

import 'server.dart';

const sessionCookie = 'vl_session';

class ApiException implements Exception {
  final String message;
  final int? status;
  const ApiException(this.message, {this.status});
  @override
  String toString() => message;
}

class AppItem {
  final String name;
  final String source;
  final bool running;
  final String? image;

  const AppItem({required this.name, required this.source, required this.running, this.image});

  factory AppItem.fromJson(Map<String, dynamic> json) => AppItem(
        name: json['name'] as String? ?? '',
        source: json['source'] as String? ?? '',
        running: json['running'] == true,
        image: json['image'] as String?,
      );
}

/// Cliente da API que o painel já expõe. Guarda só o token de sessão; a senha não é guardada.
class VerticeApi {
  final ServerAddress server;
  final String? session;
  final http.Client _client;

  VerticeApi(this.server, {this.session, http.Client? client}) : _client = client ?? http.Client();

  Map<String, String> get _headers => {
        'Accept': 'application/json',
        if (session != null) 'Cookie': '$sessionCookie=$session',
      };

  Uri _uri(String path) => server.base.resolve(path);

  /// Entra e devolve o token. Contas com 2FA ainda não são suportadas neste primeiro corte.
  Future<String> login(String username, String password) async {
    final resp = await _client
        .post(
          _uri('/api/auth/login'),
          headers: {'Content-Type': 'application/json', 'Accept': 'application/json'},
          body: jsonEncode({'username': username, 'password': password}),
        )
        .timeout(const Duration(seconds: 15));
    if (resp.statusCode == 401) {
      throw const ApiException('Usuário ou senha inválidos.', status: 401);
    }
    if (resp.statusCode == 429) {
      throw const ApiException('Muitas tentativas. Aguarde 5 minutos.', status: 429);
    }
    if (resp.statusCode != 200) {
      throw ApiException('O servidor respondeu ${resp.statusCode}.', status: resp.statusCode);
    }
    final body = jsonDecode(resp.body);
    if (body is Map && body['status'] == 'totp_required') {
      throw const ApiException('Esta conta usa 2FA. Entre pelo painel web por enquanto.');
    }
    final token = sessionFromSetCookie(resp.headers['set-cookie'], sessionCookie);
    if (token == null) {
      throw const ApiException('O servidor não enviou a sessão.');
    }
    return token;
  }

  /// Lista de apps com estado. Sessão expirada vira ApiException com status 401.
  Future<List<AppItem>> apps() async {
    final resp = await _client.get(_uri('/api/apps'), headers: _headers).timeout(const Duration(seconds: 15));
    if (resp.statusCode == 401) {
      throw const ApiException('Sua sessão expirou. Entre de novo.', status: 401);
    }
    if (resp.statusCode != 200) {
      throw ApiException('Não deu para listar os apps (${resp.statusCode}).', status: resp.statusCode);
    }
    final body = jsonDecode(resp.body) as Map<String, dynamic>;
    final list = (body['apps'] as List? ?? const []).cast<Map<String, dynamic>>();
    return list.map(AppItem.fromJson).toList();
  }

  void close() => _client.close();
}
