import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:verticelab_app/api.dart';
import 'package:verticelab_app/server.dart';

VerticeApi apiWith(http.Client client) =>
    VerticeApi(parseServerAddress('https://painel.exemplo.com.br'), session: 'tok', client: client);

void main() {
  test('containers do app vêm do gitops, com papel e situação', () async {
    final client = MockClient((req) async {
      expect(req.url.path, '/api/apps/meu-app/gitops');
      return http.Response(jsonEncode({
        'containers': [
          {'name': 'meu-app-web', 'status': 'running', 'role': 'app', 'image': 'x'},
          {'name': 'meu-app-db', 'status': 'exited', 'role': 'banco', 'image': 'y'},
          {'name': '', 'status': 'running', 'role': 'app', 'image': 'z'},
        ],
      }), 200);
    });
    final containers = await apiWith(client).appContainers('meu-app');
    expect(containers.map((c) => c.name), ['meu-app-web', 'meu-app-db']);
    expect(containers.last.status, 'exited');
  });

  test('erro ao listar containers vira mensagem', () async {
    final client = MockClient((req) async => http.Response('{}', 500));
    expect(
      () => apiWith(client).appContainers('meu-app'),
      throwsA(isA<ApiException>().having((e) => e.status, 'status', 500)),
    );
  });
}
