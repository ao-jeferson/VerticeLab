import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:verticelab_app/api.dart';
import 'package:verticelab_app/server.dart';

VerticeApi apiWith(http.Client client) => VerticeApi(parseServerAddress('https://painel.exemplo.com.br'), client: client);

void main() {
  test('login com 2FA devolve o pedido pendente, sem sessão', () async {
    final client = MockClient((req) async {
      expect(req.url.path, '/api/auth/login');
      return http.Response(jsonEncode({'status': 'totp_required', 'pending': 'pend-123'}), 200);
    });
    final result = await apiWith(client).login('ana', 'senha');
    expect(result.pending, 'pend-123');
    expect(result.token, isNull);
  });

  test('login sem 2FA devolve a sessão do cookie', () async {
    final client = MockClient((req) async {
      return http.Response(jsonEncode({'username': 'ana'}), 200,
          headers: {'set-cookie': 'vl_session=tok-9; Path=/; HttpOnly'});
    });
    final result = await apiWith(client).login('ana', 'senha');
    expect(result.token, 'tok-9');
    expect(result.pending, isNull);
  });

  test('segundo fator envia pendente e código e devolve a sessão', () async {
    final client = MockClient((req) async {
      expect(req.url.path, '/api/auth/login/totp');
      final body = jsonDecode(req.body) as Map<String, dynamic>;
      expect(body['pending'], 'pend-123');
      expect(body['code'], '654321');
      return http.Response(jsonEncode({'username': 'ana'}), 200,
          headers: {'set-cookie': 'vl_session=tok-2fa; Path=/; HttpOnly'});
    });
    final token = await apiWith(client).loginTotp('pend-123', ' 654321 ');
    expect(token, 'tok-2fa');
  });

  test('código errado ou pedido expirado vira erro 401 com mensagem clara', () async {
    final client = MockClient((req) async => http.Response('{}', 401));
    expect(
      () => apiWith(client).loginTotp('pend-123', '000000'),
      throwsA(isA<ApiException>().having((e) => e.status, 'status', 401)),
    );
  });
}
