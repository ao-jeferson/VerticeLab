import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:verticelab_app/api.dart';
import 'package:verticelab_app/server.dart';

VerticeApi apiWith(http.Client client) =>
    VerticeApi(parseServerAddress('https://painel.exemplo.com.br'), session: 'tok', client: client);

void main() {
  test('situação do servidor lê os campos que o painel já mostra', () async {
    final client = MockClient((req) async {
      expect(req.url.path, '/api/system');
      return http.Response(jsonEncode({
        'hostname': 'servidor-casa',
        'uptime_seconds': 90000,
        'cpu_percent_est': 12.4,
        'temp_c': 48,
        'load_1m': 0.5,
        'cpu_cores': 4,
        'mem_used_gb': 3.2,
        'mem_total_gb': 16.0,
        'disk_used_gb': 120.5,
        'disk_total_gb': 500.0,
      }), 200);
    });
    final h = await apiWith(client).hostStatus();
    expect(h.hostname, 'servidor-casa');
    expect(h.cpuPercent, 12.4);
    expect(h.memTotalGb, 16.0);
    expect(h.cpuCores, 4);
  });

  test('campos sem leitura viram nulos, sem quebrar', () async {
    final client = MockClient((req) async => http.Response(jsonEncode({'hostname': 'x'}), 200));
    final h = await apiWith(client).hostStatus();
    expect(h.cpuPercent, isNull);
    expect(h.tempC, isNull);
    expect(h.diskTotalGb, 0);
  });

  test('erro vira ApiException com código', () async {
    final client = MockClient((req) async => http.Response('{}', 500));
    expect(
      () => apiWith(client).hostStatus(),
      throwsA(isA<ApiException>().having((e) => e.status, 'status', 500)),
    );
  });
}
