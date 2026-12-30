import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:verticelab_app/api.dart';
import 'package:verticelab_app/server.dart';

VerticeApi apiWith(http.Client client) =>
    VerticeApi(parseServerAddress('https://painel.exemplo.com.br'), session: 'tok', client: client);

void main() {
  test('ação envia o nome do app e a ação com a sessão', () async {
    final client = MockClient((req) async {
      expect(req.method, 'POST');
      expect(req.url.path, '/api/apps/meu-app/action');
      expect(req.url.queryParameters['action'], 'restart');
      expect(req.headers['Cookie'], contains('tok'));
      return http.Response(jsonEncode({'status': 'ok', 'message': 'meu-app reiniciado.'}), 200);
    });
    expect(await apiWith(client).appAction('meu-app', 'restart'), 'meu-app reiniciado.');
  });

  test('sem permissão vira mensagem clara', () async {
    final client = MockClient((req) async => http.Response('{}', 403));
    expect(
      () => apiWith(client).appAction('meu-app', 'stop'),
      throwsA(isA<ApiException>().having((e) => e.status, 'status', 403)),
    );
  });

  test('erro do servidor usa o detalhe devolvido', () async {
    final client = MockClient((req) async => http.Response(jsonEncode({'detail': 'Docker indisponível: x'}), 502));
    expect(
      () => apiWith(client).appAction('meu-app', 'start'),
      throwsA(isA<ApiException>().having((e) => e.message, 'message', 'Docker indisponível: x')),
    );
  });
}
