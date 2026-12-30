import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:verticelab_app/api.dart';
import 'package:verticelab_app/server.dart';

VerticeApi apiWith(http.Client client) =>
    VerticeApi(parseServerAddress('https://painel.exemplo.com.br'), session: 'tok', client: client);

void main() {
  test('endereço ok traz a URL do app', () async {
    final client = MockClient((req) async {
      expect(req.url.path, '/api/apps/meu-app/address');
      return http.Response(jsonEncode({'state': 'ok', 'url': 'https://meu.exemplo.com', 'message': ''}), 200);
    });
    final a = await apiWith(client).appAddress('meu-app');
    expect(a.state, 'ok');
    expect(a.url, 'https://meu.exemplo.com');
  });

  test('sem domínio vem state none', () async {
    final client = MockClient((req) async => http.Response(jsonEncode({'state': 'none'}), 200));
    final a = await apiWith(client).appAddress('meu-app');
    expect(a.state, 'none');
    expect(a.url, '');
  });

  test('usuário comum recebe 403 com mensagem', () async {
    final client = MockClient((req) async => http.Response('{}', 403));
    expect(
      () => apiWith(client).appAddress('meu-app'),
      throwsA(isA<ApiException>().having((e) => e.status, 'status', 403)),
    );
  });
}
