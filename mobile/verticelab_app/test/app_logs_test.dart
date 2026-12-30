import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:verticelab_app/api.dart';
import 'package:verticelab_app/server.dart';

VerticeApi apiWith(http.Client client) =>
    VerticeApi(parseServerAddress('https://painel.exemplo.com.br'), session: 'tok', client: client);

void main() {
  test('logs pedem as últimas linhas do container com a sessão', () async {
    final client = MockClient((req) async {
      expect(req.url.path, '/api/containers/meu-app/logs');
      expect(req.url.queryParameters['tail'], '200');
      expect(req.headers['Cookie'], contains('tok'));
      return http.Response(jsonEncode({'name': 'meu-app', 'logs': 'linha 1\nlinha 2'}), 200);
    });
    expect(await apiWith(client).appLogs('meu-app'), 'linha 1\nlinha 2');
  });

  test('usuário comum recebe 403 com mensagem clara', () async {
    final client = MockClient((req) async => http.Response('{}', 403));
    expect(
      () => apiWith(client).appLogs('meu-app'),
      throwsA(isA<ApiException>().having((e) => e.message, 'message', 'Só o administrador vê os logs.')),
    );
  });

  test('container inexistente vira 404 com mensagem', () async {
    final client = MockClient((req) async => http.Response('{}', 404));
    expect(
      () => apiWith(client).appLogs('meu-app'),
      throwsA(isA<ApiException>().having((e) => e.status, 'status', 404)),
    );
  });
}
