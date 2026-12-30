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

/// Resultado da primeira etapa do login: ou a sessão, ou um pedido de código do segundo fator.
class LoginResult {
  final String? token;
  final String? pending;
  const LoginResult.session(this.token) : pending = null;
  const LoginResult.challenge(this.pending) : token = null;
}

class HostStatus {
  final String hostname;
  final int uptimeSeconds;
  final double? cpuPercent;
  final double? tempC;
  final double? load1m;
  final int cpuCores;
  final double memUsedGb;
  final double memTotalGb;
  final double diskUsedGb;
  final double diskTotalGb;

  const HostStatus({
    required this.hostname,
    required this.uptimeSeconds,
    required this.cpuPercent,
    required this.tempC,
    required this.load1m,
    required this.cpuCores,
    required this.memUsedGb,
    required this.memTotalGb,
    required this.diskUsedGb,
    required this.diskTotalGb,
  });

  static double? _d(Object? v) => v is num ? v.toDouble() : null;

  factory HostStatus.fromJson(Map<String, dynamic> j) => HostStatus(
        hostname: j['hostname'] as String? ?? '',
        uptimeSeconds: (j['uptime_seconds'] as num?)?.toInt() ?? 0,
        cpuPercent: _d(j['cpu_percent_est']),
        tempC: _d(j['temp_c']),
        load1m: _d(j['load_1m']),
        cpuCores: (j['cpu_cores'] as num?)?.toInt() ?? 0,
        memUsedGb: _d(j['mem_used_gb']) ?? 0,
        memTotalGb: _d(j['mem_total_gb']) ?? 0,
        diskUsedGb: _d(j['disk_used_gb']) ?? 0,
        diskTotalGb: _d(j['disk_total_gb']) ?? 0,
      );
}

class AppAlert {
  final String kind;
  final String app;
  final String text;
  final String started;
  final String? ended;

  const AppAlert({required this.kind, required this.app, required this.text, required this.started, this.ended});

  bool get active => ended == null;

  factory AppAlert.fromJson(Map<String, dynamic> json) => AppAlert(
        kind: json['kind'] as String? ?? '',
        app: json['app'] as String? ?? '',
        text: json['text'] as String? ?? '',
        // Alertas atuais trazem since; o histórico traz started/ended.
        started: (json['started'] ?? json['since']) as String? ?? '',
        ended: json['ended'] as String?,
      );
}

class AppContainer {
  final String name;
  final String status;
  final String role;
  const AppContainer({required this.name, required this.status, required this.role});

  factory AppContainer.fromJson(Map<String, dynamic> json) => AppContainer(
        name: json['name'] as String? ?? '',
        status: json['status'] as String? ?? '',
        role: json['role'] as String? ?? '',
      );
}

class AppVersion {
  final String sha;
  final String at;
  final String subject;
  final bool current;
  final bool pinned;
  const AppVersion({
    required this.sha,
    required this.at,
    required this.subject,
    required this.current,
    required this.pinned,
  });

  factory AppVersion.fromJson(Map<String, dynamic> json) => AppVersion(
        sha: json['sha'] as String? ?? '',
        at: json['at'] as String? ?? '',
        subject: json['subject'] as String? ?? '',
        current: json['current'] == true,
        pinned: json['pinned'] == true,
      );
}

class AppAddress {
  final String state;
  final String url;
  final String message;
  const AppAddress({required this.state, required this.url, required this.message});

  factory AppAddress.fromJson(Map<String, dynamic> json) => AppAddress(
        state: json['state'] as String? ?? 'unknown',
        url: json['url'] as String? ?? '',
        message: json['message'] as String? ?? '',
      );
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

  /// Primeira etapa do login. Conta com 2FA recebe um pedido pendente; o código vai em loginTotp.
  Future<LoginResult> login(String username, String password) async {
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
      final pending = body['pending'];
      if (pending is! String || pending.isEmpty) {
        throw const ApiException('O servidor pediu o segundo fator sem o pedido. Tente de novo.');
      }
      return LoginResult.challenge(pending);
    }
    return LoginResult.session(_sessionOf(resp));
  }

  /// Segunda etapa do login: o código do app de autenticação, ou um código de recuperação.
  /// O pedido pendente vale só por pouco tempo e só uma vez; se expirar, volta ao início.
  Future<String> loginTotp(String pending, String code) async {
    final resp = await _client
        .post(
          _uri('/api/auth/login/totp'),
          headers: {'Content-Type': 'application/json', 'Accept': 'application/json'},
          body: jsonEncode({'pending': pending, 'code': code.trim()}),
        )
        .timeout(const Duration(seconds: 15));
    if (resp.statusCode == 401) {
      throw const ApiException('Código inválido ou expirado. Volte e entre de novo.', status: 401);
    }
    if (resp.statusCode == 429) {
      throw const ApiException('Muitas tentativas. Aguarde 5 minutos.', status: 429);
    }
    if (resp.statusCode != 200) {
      throw ApiException('O servidor respondeu ${resp.statusCode}.', status: resp.statusCode);
    }
    return _sessionOf(resp);
  }

  String _sessionOf(http.Response resp) {
    final token = sessionFromSetCookie(resp.headers['set-cookie'], sessionCookie);
    if (token == null) {
      throw const ApiException('O servidor não enviou a sessão.');
    }
    return token;
  }

  /// Lista de apps com estado. Sessão expirada vira ApiException com status 401.
  /// Situação do servidor: CPU, memória, disco, temperatura e tempo ligado. Só leitura.
  Future<HostStatus> hostStatus() async {
    final resp = await _client.get(_uri('/api/system'), headers: _headers).timeout(const Duration(seconds: 20));
    if (resp.statusCode == 401) {
      throw const ApiException('Sua sessão expirou. Entre de novo.', status: 401);
    }
    if (resp.statusCode != 200) {
      throw ApiException('Não deu para ler a situação do servidor (${resp.statusCode}).', status: resp.statusCode);
    }
    final body = jsonDecode(resp.body);
    if (body is! Map) {
      throw const ApiException('Resposta inesperada do servidor.');
    }
    return HostStatus.fromJson(Map<String, dynamic>.from(body));
  }

  /// Alertas que estão acontecendo agora. Só leitura.
  Future<List<AppAlert>> alertsNow() async {
    return _alertList('/api/alerts');
  }

  /// Histórico recente de alertas (mais novos primeiro). Só leitura.
  Future<List<AppAlert>> alertHistory({int limit = 30}) async {
    return _alertList('/api/alerts/history?limit=$limit');
  }

  Future<List<AppAlert>> _alertList(String path) async {
    final resp = await _client.get(_uri(path), headers: _headers).timeout(const Duration(seconds: 20));
    if (resp.statusCode == 401) {
      throw const ApiException('Sua sessão expirou. Entre de novo.', status: 401);
    }
    if (resp.statusCode != 200) {
      throw ApiException('Não deu para ler os alertas (${resp.statusCode}).', status: resp.statusCode);
    }
    final body = jsonDecode(resp.body);
    if (body is! Map || body['alerts'] is! List) {
      throw const ApiException('Resposta inesperada do servidor.');
    }
    return (body['alerts'] as List)
        .whereType<Map>()
        .map((a) => AppAlert.fromJson(Map<String, dynamic>.from(a)))
        .toList();
  }

  /// Containers do app, do mesmo jeito que a tela do site agrupa (rota gitops, campo containers).
  Future<List<AppContainer>> appContainers(String name) async {
    final resp = await _client
        .get(_uri('/api/apps/${Uri.encodeComponent(name)}/gitops'), headers: _headers)
        .timeout(const Duration(seconds: 25));
    if (resp.statusCode == 401) {
      throw const ApiException('Sua sessão expirou. Entre de novo.', status: 401);
    }
    if (resp.statusCode != 200) {
      throw ApiException('Não deu para listar os containers (${resp.statusCode}).', status: resp.statusCode);
    }
    final body = jsonDecode(resp.body);
    if (body is! Map || body['containers'] is! List) {
      throw const ApiException('Resposta inesperada do servidor.');
    }
    return (body['containers'] as List)
        .whereType<Map>()
        .map((c) => AppContainer.fromJson(Map<String, dynamic>.from(c)))
        .where((c) => c.name.isNotEmpty)
        .toList();
  }

  /// Lista da loja, com busca. Mesma rota do site. Qualquer usuário logado.
  Future<List<CatalogApp>> catalogApps({String query = ''}) async {
    final q = Uri.encodeQueryComponent(query);
    final resp = await _client
        .get(_uri('/api/catalog?q=$q&per_page=24'), headers: _headers)
        .timeout(const Duration(seconds: 20));
    if (resp.statusCode == 401) {
      throw const ApiException('Sua sessão expirou. Entre de novo.', status: 401);
    }
    if (resp.statusCode != 200) {
      throw ApiException('Não deu para carregar a loja (${resp.statusCode}).', status: resp.statusCode);
    }
    final body = jsonDecode(resp.body);
    if (body is! Map || body['apps'] is! List) {
      throw const ApiException('Resposta inesperada do servidor.');
    }
    return (body['apps'] as List)
        .whereType<Map>()
        .map((a) => CatalogApp.fromJson(Map<String, dynamic>.from(a)))
        .where((a) => a.id.isNotEmpty)
        .toList();
  }

  /// Conferência da instalação, sem mudar nada no servidor. Só admin.
  Future<Map<String, dynamic>> publishPreview(Map<String, dynamic> request) =>
      _publishCall('/api/publish/preview', request);

  /// Instala. Só admin. Pode demorar: o servidor responde quando termina.
  Future<String> publish(Map<String, dynamic> request) async {
    final body = await _publishCall('/api/publish', request, timeout: const Duration(seconds: 240));
    return (body['message'] as String?) ?? (body['status'] as String?) ?? 'Instalado.';
  }

  Future<Map<String, dynamic>> _publishCall(String path, Map<String, dynamic> request,
      {Duration timeout = const Duration(seconds: 60)}) async {
    final resp = await _client
        .post(
          _uri(path),
          headers: {..._headers, 'Content-Type': 'application/json'},
          body: jsonEncode(request),
        )
        .timeout(timeout);
    final body = _jsonOrNull(resp.body) ?? const <String, dynamic>{};
    if (resp.statusCode == 200) return body;
    final detail = (body['detail'] as String?) ?? '';
    if (resp.statusCode == 401) {
      throw const ApiException('Sua sessão expirou. Entre de novo.', status: 401);
    }
    if (resp.statusCode == 403) {
      throw const ApiException('Só o administrador instala apps.', status: 403);
    }
    if (resp.statusCode == 409) {
      throw ApiException(detail.isEmpty ? 'O servidor pediu confirmação extra.' : detail, status: 409);
    }
    throw ApiException(detail.isEmpty ? 'O servidor respondeu ${resp.statusCode}.' : detail, status: resp.statusCode);
  }

  /// Aplica uma versão do histórico (mesma rota do site). Só admin.
  /// Com risco de dados, o servidor responde 409 com o motivo: a tela pede confirmação e manda
  /// de novo com acceptDataLoss. A versão atual continua no histórico do Git.
  Future<String> applyVersion(String name, String sha, {bool acceptDataLoss = false}) async {
    final resp = await _client
        .post(
          _uri('/api/apps/${Uri.encodeComponent(name)}/versions/$sha/apply'),
          headers: {..._headers, 'Content-Type': 'application/json'},
          body: jsonEncode({'accept_data_loss': acceptDataLoss}),
        )
        .timeout(const Duration(seconds: 120));
    final body = _jsonOrNull(resp.body);
    if (resp.statusCode == 200) {
      return (body?['message'] as String?) ?? '$name: versão aplicada.';
    }
    final detail = (body?['detail'] as String?) ?? '';
    if (resp.statusCode == 401) {
      throw const ApiException('Sua sessão expirou. Entre de novo.', status: 401);
    }
    if (resp.statusCode == 403) {
      throw const ApiException('Só o administrador troca de versão.', status: 403);
    }
    if (resp.statusCode == 409) {
      throw ApiException(detail.isEmpty ? 'O servidor recusou a troca.' : detail, status: 409);
    }
    throw ApiException(detail.isEmpty ? 'O servidor respondeu ${resp.statusCode}.' : detail, status: resp.statusCode);
  }

  static Map<String, dynamic>? _jsonOrNull(String text) {
    try {
      final v = jsonDecode(text);
      return v is Map ? Map<String, dynamic>.from(v) : null;
    } catch (_) {
      return null;
    }
  }

  /// Histórico de versões do app (Git). Só leitura. Qualquer usuário logado.
  Future<List<AppVersion>> appVersions(String name) async {
    final resp = await _client
        .get(_uri('/api/apps/${Uri.encodeComponent(name)}/versions'), headers: _headers)
        .timeout(const Duration(seconds: 20));
    if (resp.statusCode == 401) {
      throw const ApiException('Sua sessão expirou. Entre de novo.', status: 401);
    }
    if (resp.statusCode == 404) {
      throw const ApiException('Este app ainda não tem histórico de versões.', status: 404);
    }
    if (resp.statusCode != 200) {
      throw ApiException('Não deu para ler as versões (${resp.statusCode}).', status: resp.statusCode);
    }
    final body = jsonDecode(resp.body);
    if (body is! Map || body['versions'] is! List) {
      throw const ApiException('Resposta inesperada do servidor.');
    }
    return (body['versions'] as List)
        .whereType<Map>()
        .map((v) => AppVersion.fromJson(Map<String, dynamic>.from(v)))
        .toList();
  }

  /// Últimas linhas de log do container do app. Só admin: o servidor recusa outros usuários.
  Future<String> appLogs(String name, {int tail = 200}) async {
    final resp = await _client
        .get(_uri('/api/containers/${Uri.encodeComponent(name)}/logs?tail=$tail'), headers: _headers)
        .timeout(const Duration(seconds: 20));
    if (resp.statusCode == 401) {
      throw const ApiException('Sua sessão expirou. Entre de novo.', status: 401);
    }
    if (resp.statusCode == 403) {
      throw const ApiException('Só o administrador vê os logs.', status: 403);
    }
    if (resp.statusCode == 404) {
      throw const ApiException('Não encontrei o container deste app.', status: 404);
    }
    if (resp.statusCode != 200) {
      throw ApiException('Não deu para ler os logs (${resp.statusCode}).', status: resp.statusCode);
    }
    final body = jsonDecode(resp.body);
    if (body is! Map || body['logs'] is! String) {
      throw const ApiException('Resposta inesperada do servidor.');
    }
    return body['logs'] as String;
  }

  /// Endereço do app no domínio, com o estado do teste feito pelo servidor. Só admin.
  /// state: none (sem domínio ou sem rota), ok, wrong (motivo em message) ou unknown.
  Future<AppAddress> appAddress(String name) async {
    final resp = await _client
        .get(_uri('/api/apps/${Uri.encodeComponent(name)}/address'), headers: _headers)
        .timeout(const Duration(seconds: 20));
    if (resp.statusCode == 401) {
      throw const ApiException('Sua sessão expirou. Entre de novo.', status: 401);
    }
    if (resp.statusCode == 403) {
      throw const ApiException('Só o administrador vê o endereço.', status: 403);
    }
    if (resp.statusCode != 200) {
      throw ApiException('Não deu para testar o endereço (${resp.statusCode}).', status: resp.statusCode);
    }
    final body = jsonDecode(resp.body);
    if (body is! Map) {
      throw const ApiException('Resposta inesperada do servidor.');
    }
    return AppAddress.fromJson(Map<String, dynamic>.from(body));
  }

  /// Inicia, para ou reinicia um app inteiro. Só admin; o servidor recusa outros.
  Future<String> appAction(String name, String action) async {
    assert(const {'start', 'stop', 'restart'}.contains(action));
    final resp = await _client
        .post(_uri('/api/apps/${Uri.encodeComponent(name)}/action?action=$action'), headers: _headers)
        .timeout(const Duration(seconds: 60));
    if (resp.statusCode == 401) {
      throw const ApiException('Sua sessão expirou. Entre de novo.', status: 401);
    }
    if (resp.statusCode == 403) {
      throw const ApiException('Só o administrador pode mexer nos apps.', status: 403);
    }
    String? detail;
    try {
      final body = jsonDecode(resp.body);
      if (body is Map && body['message'] is String) detail = body['message'] as String;
      if (body is Map && body['detail'] is String) detail = body['detail'] as String;
    } catch (_) {}
    if (resp.statusCode != 200) {
      throw ApiException(detail ?? 'O servidor respondeu ${resp.statusCode}.', status: resp.statusCode);
    }
    return detail ?? '$name: feito.';
  }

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

class CatalogApp {
  final String id;
  final String name;
  final String description;
  final String image;
  final int port;
  final bool installed;

  const CatalogApp({
    required this.id,
    required this.name,
    required this.description,
    required this.image,
    required this.port,
    required this.installed,
  });

  factory CatalogApp.fromJson(Map<String, dynamic> j) => CatalogApp(
        id: j['id'] as String? ?? '',
        name: j['name'] as String? ?? (j['id'] as String? ?? ''),
        description: j['description'] as String? ?? '',
        image: j['image'] as String? ?? '',
        port: (j['port'] as num?)?.toInt() ?? 0,
        installed: j['installed'] == true,
      );
}
