import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:verticelab_app/api.dart';
import 'package:verticelab_app/loja.dart';
import 'package:verticelab_app/server.dart';

VerticeApi apiWith(http.Client client) =>
    VerticeApi(parseServerAddress('https://painel.exemplo.com.br'), session: 'tok', client: client);

void main() {
  test('lista da loja manda a busca e lê os apps', () async {
    final client = MockClient((req) async {
      expect(req.url.path, '/api/catalog');
      expect(req.url.queryParameters['q'], 'calibre');
      return http.Response(jsonEncode({'apps': [
        {'id': 'calibre-web', 'name': 'Calibre Web', 'description': 'Biblioteca', 'image': 'x', 'port': 8083, 'installed': false},
        {'id': '', 'name': 'sem id'},
      ], 'total': 2}), 200);
    });
    final apps = await apiWith(client).catalogApps(query: 'calibre');
    expect(apps.length, 1);
    expect(apps.single.port, 8083);
  });

  test('instalar manda a mesma requisição da conferência', () async {
    final bodies = <Map<String, dynamic>>[];
    final client = MockClient((req) async {
      expect(req.url.path, '/api/publish');
      bodies.add(jsonDecode(req.body) as Map<String, dynamic>);
      return http.Response(jsonEncode({'status': 'ok', 'message': 'calibre-web foi instalado.'}), 200);
    });
    final msg = await apiWith(client).publish({'app_id': 'calibre-web', 'image': 'x', 'port': 8083});
    expect(msg, 'calibre-web foi instalado.');
    expect(bodies.single['app_id'], 'calibre-web');
  });

  test('conferência sem erro, risco nem dados vira instalação pelo celular', () {
    final check = checkFromPreview({'errors': [], 'risks': [], 'data_warning': null, 'changes': ['Nova pasta de dados']});
    expect(check.needsSite, isFalse);
    expect(check.changes, ['Nova pasta de dados']);
  });

  test('erro na conferência manda para o site', () {
    final check = checkFromPreview({'errors': ['porta em uso'], 'risks': [], 'data_warning': null});
    expect(check.needsSite, isTrue);
  });

  test('dados já existentes no servidor mandam para o site', () {
    final check = checkFromPreview({'errors': [], 'risks': [], 'data_warning': {'folders': ['/dados']}});
    expect(check.needsSite, isTrue);
  });

  test('risco de acesso amplo manda para o site', () {
    final check = checkFromPreview({'errors': [], 'risks': [{'x': 1}], 'data_warning': null});
    expect(check.needsSite, isTrue);
  });

  test('usuário comum não instala: 403 com mensagem clara', () async {
    final client = MockClient((req) async => http.Response('{}', 403));
    expect(
      () => apiWith(client).publish({'app_id': 'x', 'image': 'x', 'port': 1}),
      throwsA(isA<ApiException>().having((e) => e.message, 'message', 'Só o administrador instala apps.')),
    );
  });

  test('409 de dados vira mensagem para o site', () async {
    final client = MockClient((req) async => http.Response(jsonEncode({'detail': 'Os dados estão no container.'}), 409));
    expect(
      () => apiWith(client).publish({'app_id': 'x', 'image': 'x', 'port': 1}),
      throwsA(isA<ApiException>().having((e) => e.status, 'status', 409)),
    );
  });
}
