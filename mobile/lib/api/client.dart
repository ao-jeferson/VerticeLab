import 'dart:convert';

import 'package:http/http.dart' as http;

/// Nome do cookie de sessão que a API do VerticeLab devolve no login (app/auth.py).
const sessionCookieName = 'vl_session';

/// Erro de uma chamada à API. [message] é o `detail` da resposta, o mesmo texto que o painel mostra.
class ApiException implements Exception {
  ApiException(this.status, this.message, {this.code});

  final int status;
  final String message;
  final String? code;

  bool get needsLogin => status == 401;
  bool get mustChangePassword => status == 403 && code == 'password_change_required';

  @override
  String toString() => message;
}

/// Cliente HTTP da API. O app não tem a origem do navegador, então guarda o cookie de sessão e o envia a cada chamada.
class ApiClient {
  ApiClient({required String baseUrl, http.Client? httpClient, this.sessionToken})
      : baseUrl = normalizeBaseUrl(baseUrl),
        _http = httpClient ?? http.Client();

  /// Endereço do servidor, por exemplo `http://192.168.0.10:8080`. Sem barra no fim.
  final String baseUrl;
  final http.Client _http;

  /// Valor do cookie `vl_session`. Fica nulo quando não há sessão.
  String? sessionToken;

  /// Aceita o que a pessoa digitar (`192.168.0.10:8080`, `http://...`) e devolve a URL base.
  /// Só http e https são aceitos: o resto é erro de digitação.
  static String normalizeBaseUrl(String raw) {
    var text = raw.trim();
    if (text.isEmpty) throw ArgumentError('Informe o endereço do servidor.');
    if (!text.startsWith('http://') && !text.startsWith('https://')) {
      text = 'http://$text';
    }
    final uri = Uri.parse(text);
    if (uri.host.isEmpty || (uri.scheme != 'http' && uri.scheme != 'https')) {
      throw ArgumentError('Endereço inválido. Exemplo: 192.168.0.10:8080');
    }
    return text.replaceAll(RegExp(r'/+$'), '');
  }

  Uri _uri(String path, [Map<String, String>? query]) =>
      Uri.parse('$baseUrl$path').replace(queryParameters: query);

  Map<String, String> _headers({bool json = false}) => {
        'Accept': 'application/json',
        if (json) 'Content-Type': 'application/json',
        if (sessionToken != null) 'Cookie': '$sessionCookieName=$sessionToken',
      };

  /// Lê o cookie `vl_session` de um cabeçalho Set-Cookie. Devolve nulo se ele não vier.
  static String? parseSessionCookie(String? setCookie) {
    if (setCookie == null) return null;
    final match = RegExp('$sessionCookieName=([^;,\\s]+)').firstMatch(setCookie);
    return match?.group(1);
  }

  Future<Map<String, dynamic>> login(String username, String password) async {
    final response = await _http.post(
      _uri('/api/auth/login'),
      headers: _headers(json: true),
      body: jsonEncode({'username': username, 'password': password}),
    );
    _check(response);
    final token = parseSessionCookie(response.headers['set-cookie']);
    if (token == null) {
      throw ApiException(response.statusCode, 'O servidor não devolveu a sessão.');
    }
    sessionToken = token;
    return me();
  }

  Future<Map<String, dynamic>> me() async => await _get('/api/auth/me') as Map<String, dynamic>;

  Future<void> logout() async {
    try {
      await _post('/api/auth/logout');
    } finally {
      sessionToken = null;
    }
  }

  Future<dynamic> _get(String path, [Map<String, String>? query]) async {
    final response = await _http.get(_uri(path, query), headers: _headers());
    _check(response);
    return jsonDecode(utf8.decode(response.bodyBytes));
  }

  Future<dynamic> _post(String path, [Object? body, Map<String, String>? query]) async {
    final response = await _http.post(
      _uri(path, query),
      headers: _headers(json: body != null),
      body: body == null ? null : jsonEncode(body),
    );
    _check(response);
    if (response.body.isEmpty) return null;
    return jsonDecode(utf8.decode(response.bodyBytes));
  }

  // Rotas que o painel usa. Cada uma existe em app/main.py; o que o usuário comum pode chamar está em app/access.py.

  /// Métricas do host (CPU, memória, discos). Disponível para qualquer usuário logado.
  Future<Map<String, dynamic>> system() async => await _get('/api/system') as Map<String, dynamic>;

  /// Apps instalados: pastas do GitOps e containers rodando. Disponível para qualquer usuário logado.
  Future<List<Map<String, dynamic>>> apps() async {
    final data = await _get('/api/apps') as Map<String, dynamic>;
    return (data['apps'] as List).cast<Map<String, dynamic>>();
  }

  /// Containers do Docker, com estado e imagem.
  Future<List<Map<String, dynamic>>> containers() async {
    final data = await _get('/api/containers') as Map<String, dynamic>;
    return (data['containers'] as List).cast<Map<String, dynamic>>();
  }

  /// Liga, desliga ou reinicia um container. Só administrador (a API recusa o resto).
  Future<void> containerAction(String name, String action) async {
    assert(action == 'start' || action == 'stop' || action == 'restart');
    await _post('/api/containers/${Uri.encodeComponent(name)}/action', null, {'action': action});
  }

  /// Widgets do Início da conta de quem entrou.
  Future<List<Map<String, dynamic>>> widgets() async {
    final data = await _get('/api/widgets') as Map<String, dynamic>;
    return (data['widgets'] as List).cast<Map<String, dynamic>>();
  }

  void _check(http.Response response) {
    if (response.statusCode >= 200 && response.statusCode < 300) return;
    String message = 'Erro ${response.statusCode} na API.';
    String? code;
    try {
      final body = jsonDecode(utf8.decode(response.bodyBytes));
      if (body is Map && body['detail'] is String) message = body['detail'] as String;
      if (body is Map && body['code'] is String) code = body['code'] as String;
    } catch (_) {
      // Resposta sem JSON: fica a mensagem genérica.
    }
    if (response.statusCode == 403 && message == 'password_change_required') {
      message = 'Troque a senha no painel web antes de usar o app.';
      code = 'password_change_required';
    }
    throw ApiException(response.statusCode, message, code: code);
  }

  void close() => _http.close();
}
