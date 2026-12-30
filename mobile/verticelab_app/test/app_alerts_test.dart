import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:verticelab_app/api.dart';
import 'package:verticelab_app/server.dart';

VerticeApi apiWith(http.Client client) =>
    VerticeApi(parseServerAddress('https://painel.exemplo.com.br'), session: 'tok', client: client);

void main() {
  test('alertas atuais vêm com since e são ativos', () async {
    final client = MockClient((req) async {
      expect(req.url.path, '/api/alerts');
      return http.Response(jsonEncode({'alerts': [
        {'key': 'k1', 'kind': 'disco', 'app': 'meu-app', 'text': 'Disco cheio', 'since': '2026-12-30T10:00:00Z'},
      ]}), 200);
    });
    final alerts = await apiWith(client).alertsNow();
    expect(alerts.single.active, isTrue);
    expect(alerts.single.started, '2026-12-30T10:00:00Z');
  });

  test('histórico traz started e ended e marca encerrados', () async {
    final client = MockClient((req) async {
      expect(req.url.path, '/api/alerts/history');
      expect(req.url.queryParameters['limit'], '30');
      return http.Response(jsonEncode({'alerts': [
        {'id': 2, 'kind': 'cpu', 'app': '', 'text': 'CPU alta', 'started': '2026-12-29T08:00:00Z', 'ended': '2026-12-29T08:20:00Z', 'notified': true},
      ]}), 200);
    });
    final history = await apiWith(client).alertHistory();
    expect(history.single.active, isFalse);
    expect(history.single.ended, '2026-12-29T08:20:00Z');
  });

  test('erro do servidor vira ApiException com o código', () async {
    final client = MockClient((req) async => http.Response('{}', 503));
    expect(
      () => apiWith(client).alertsNow(),
      throwsA(isA<ApiException>().having((e) => e.status, 'status', 503)),
    );
  });
}
