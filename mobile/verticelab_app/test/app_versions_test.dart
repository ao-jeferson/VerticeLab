import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:verticelab_app/api.dart';
import 'package:verticelab_app/server.dart';

VerticeApi apiWith(http.Client client) =>
    VerticeApi(parseServerAddress('https://painel.exemplo.com.br'), session: 'tok', client: client);

void main() {
  test('versões chegam na ordem do servidor com o estado de uso', () async {
    final client = MockClient((req) async {
      expect(req.url.path, '/api/apps/meu-app/versions');
      return http.Response(jsonEncode({
        'versions': [
          {'sha': 'a1', 'at': '2026-12-30', 'subject': 'Atualizar meu-app', 'current': true, 'pinned': false},
          {'sha': 'b2', 'at': '2026-12-20', 'subject': 'Versão anterior', 'current': false, 'pinned': false},
        ],
        'running': [],
        'can_back': true,
        'can_forward': false,
      }), 200);
    });
    final versions = await apiWith(client).appVersions('meu-app');
    expect(versions.length, 2);
    expect(versions.first.current, isTrue);
    expect(versions.last.subject, 'Versão anterior');
  });

  test('app sem histórico vira 404 com mensagem', () async {
    final client = MockClient((req) async => http.Response('{}', 404));
    expect(
      () => apiWith(client).appVersions('meu-app'),
      throwsA(isA<ApiException>().having((e) => e.status, 'status', 404)),
    );
  });
}
