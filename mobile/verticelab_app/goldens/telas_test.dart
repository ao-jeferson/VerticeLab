// Capturas das telas principais, para conferência visual.
// Rodar: flutter test --update-goldens goldens/telas_test.dart
// Gera PNGs em goldens/telas/. No CI, o job os envia como artefato "telas-flutter".
// A fonte é a Roboto (goldens/fonts/Roboto.ttf), a do Android. Sem ela, o teste usa blocos (Ahem).
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:verticelab_app/api.dart';
import 'package:verticelab_app/main.dart';
import 'package:verticelab_app/server.dart';

const _apps = [
  ['nextcloud', 'docker', true, 'nextcloud:29'],
  ['calibre-web', 'git', true, 'linuxserver/calibre-web:latest'],
  ['vaultwarden', 'git', true, 'vaultwarden/server:1.32'],
  ['gitea', 'git', true, 'gitea/gitea:1.22'],
  ['jellyfin', 'git', false, 'jellyfin/jellyfin:10.9'],
  ['homarr', 'git', true, 'ghcr.io/ajnart/homarr:0.15'],
  ['uptime-kuma', 'git', true, 'louislam/uptime-kuma:1'],
  ['aria2', 'docker', false, 'p3terx/aria2-pro'],
  ['pihole', 'git', true, 'pihole/pihole:2024.07'],
  ['immich', 'git', true, 'ghcr.io/immich-app/immich-server:v1.106'],
  ['paperless', 'git', false, 'paperlessngx/paperless-ngx:2.10'],
  ['mealie', 'git', true, 'hkotel/mealie:v1.0'],
];

MockClient _client() => MockClient((req) async {
      final path = req.url.path;
      Object body;
      if (path == '/api/apps') {
        body = {
          'apps': [
            for (final a in _apps) {'name': a[0], 'source': a[1], 'running': a[2], 'image': a[3]},
          ],
        };
      } else if (path.endsWith('/address')) {
        body = {'state': 'ok', 'url': 'https://${path.split('/')[3]}.exemplo.com.br', 'message': ''};
      } else if (path.endsWith('/versions')) {
        body = {
          'versions': [
            for (var i = 0; i < 6; i++)
              {
                'sha': 'a1b2c3d$i',
                'at': '2026-12-${30 - i * 3}',
                'subject': i == 0 ? 'Atualizar nextcloud para 29' : 'Ajuste de porta e volumes ($i)',
                'current': i == 0,
                'pinned': false,
              },
          ],
          'running': [],
          'can_back': true,
          'can_forward': false,
        };
      } else if (path == '/api/system') {
        body = {
          'hostname': 'servidor-casa',
          'uptime_seconds': 352800,
          'cpu_percent_est': 18.0,
          'temp_c': 51,
          'load_1m': 0.42,
          'cpu_cores': 8,
          'mem_used_gb': 6.4,
          'mem_total_gb': 32.0,
          'disk_used_gb': 210.0,
          'disk_total_gb': 932.0,
        };
      } else {
        return http.Response('{}', 404);
      }
      return http.Response(jsonEncode(body), 200);
    });

VerticeApi _api() => VerticeApi(parseServerAddress('https://painel.exemplo.com.br'), session: 'tok', client: _client());

Future<void> _loadRoboto() async {
  final file = File('goldens/fonts/Roboto.ttf');
  if (!file.existsSync()) return;
  final loader = FontLoader('Roboto')
    ..addFont(Future.value(ByteData.sublistView(Uint8List.fromList(file.readAsBytesSync()))));
  await loader.load();
}

Widget _app(Widget home) => MaterialApp(theme: ThemeData(fontFamily: 'Roboto'), home: home);

void _phone(WidgetTester tester) {
  tester.view.physicalSize = const Size(390 * 2, 844 * 2);
  tester.view.devicePixelRatio = 2.0;
  addTearDown(tester.view.resetPhysicalSize);
  addTearDown(tester.view.resetDevicePixelRatio);
}

void main() {
  setUpAll(_loadRoboto);

  testWidgets('lista de apps no celular', (tester) async {
    _phone(tester);
    await tester.pumpWidget(_app(AppsPage(api: _api())));
    await tester.pumpAndSettle();
    await expectLater(find.byType(MaterialApp), matchesGoldenFile('telas/apps_celular.png'));
  });

  testWidgets('busca na lista de apps no celular', (tester) async {
    _phone(tester);
    await tester.pumpWidget(_app(AppsPage(api: _api())));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField), 'calibre');
    await tester.pumpAndSettle();
    await expectLater(find.byType(MaterialApp), matchesGoldenFile('telas/apps_busca_celular.png'));
  });

  testWidgets('detalhe de um app no celular', (tester) async {
    _phone(tester);
    final app = AppItem(name: 'nextcloud', source: 'docker', running: true, image: 'nextcloud:29');
    await tester.pumpWidget(_app(AppDetailPage(api: _api(), app: app)));
    await tester.pumpAndSettle();
    await expectLater(find.byType(MaterialApp), matchesGoldenFile('telas/app_detalhe_celular.png'));
  });

  testWidgets('versões de um app no celular', (tester) async {
    _phone(tester);
    await tester.pumpWidget(_app(AppVersionsPage(api: _api(), name: 'nextcloud')));
    await tester.pumpAndSettle();
    await expectLater(find.byType(MaterialApp), matchesGoldenFile('telas/versoes_celular.png'));
  });

  testWidgets('situação do servidor no celular', (tester) async {
    _phone(tester);
    await tester.pumpWidget(_app(HostStatusPage(api: _api())));
    await tester.pumpAndSettle();
    await expectLater(find.byType(MaterialApp), matchesGoldenFile('telas/servidor_celular.png'));
  });

  testWidgets('lista de apps no desktop', (tester) async {
    tester.view.physicalSize = const Size(1280, 800);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    await tester.pumpWidget(_app(AppsPage(api: _api())));
    await tester.pumpAndSettle();
    await expectLater(find.byType(MaterialApp), matchesGoldenFile('telas/apps_desktop.png'));
  });
}
