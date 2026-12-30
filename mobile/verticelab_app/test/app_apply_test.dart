import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:verticelab_app/api.dart';
import 'package:verticelab_app/server.dart';

VerticeApi apiWith(http.Client client) =>
    VerticeApi(parseServerAddress('https://painel.exemplo.com.br'), session: 'tok', client: client);

void main() {
  test('aplicar envia a versão, a sessão e accept_data_loss', () async {
    final client = MockClient((req) async {
      expect(req.method, 'POST');
      expect(req.url.path, '/api/apps/meu-app/versions/abc123/apply');
      expect(req.headers['Cookie'], contains('tok'));
      expect(jsonDecode(req.body), {'accept_data_loss': false});
      return http.Response(jsonEncode({'status': 'ok', 'message': 'meu-app foi trocado para a versão abc123.'}), 200);
    });
    expect(await apiWith(client).applyVersion('meu-app', 'abc123'), 'meu-app foi trocado para a versão abc123.');
  });

  test('409 traz o motivo do servidor, sem trocar a mensagem', () async {
    final client = MockClient((req) async => http.Response(
          jsonEncode({'detail': 'Os dados de meu-app estão só dentro do container.'}), 409));
    expect(
      () => apiWith(client).applyVersion('meu-app', 'abc123'),
      throwsA(isA<ApiException>()
          .having((e) => e.status, 'status', 409)
          .having((e) => e.message, 'message', 'Os dados de meu-app estão só dentro do container.')),
    );
  });

  test('confirmar o risco manda accept_data_loss true', () async {
    final client = MockClient((req) async {
      expect(jsonDecode(req.body), {'accept_data_loss': true});
      return http.Response(jsonEncode({'message': 'ok'}), 200);
    });
    await apiWith(client).applyVersion('meu-app', 'abc123', acceptDataLoss: true);
  });

  test('usuário comum recebe 403 com mensagem clara', () async {
    final client = MockClient((req) async => http.Response('{}', 403));
    expect(
      () => apiWith(client).applyVersion('meu-app', 'abc123'),
      throwsA(isA<ApiException>().having((e) => e.message, 'message', 'Só o administrador troca de versão.')),
    );
  });
}
