import 'package:flutter_test/flutter_test.dart';
import 'package:verticelab_app/api/client.dart';

void main() {
  group('normalizeBaseUrl', () {
    test('acrescenta http quando a pessoa digita só IP e porta', () {
      expect(ApiClient.normalizeBaseUrl('192.168.0.10:8080'), 'http://192.168.0.10:8080');
    });

    test('mantém https e remove barras do fim', () {
      expect(ApiClient.normalizeBaseUrl('https://casa.local/'), 'https://casa.local');
    });

    test('recusa endereço vazio', () {
      expect(() => ApiClient.normalizeBaseUrl('   '), throwsArgumentError);
    });
  });

  group('parseSessionCookie', () {
    test('lê o valor de vl_session do Set-Cookie do login', () {
      const header = 'vl_session=abc123; Max-Age=604800; HttpOnly; SameSite=Strict; Path=/';
      expect(ApiClient.parseSessionCookie(header), 'abc123');
    });

    test('devolve nulo quando não há cookie de sessão', () {
      expect(ApiClient.parseSessionCookie('outro=1; Path=/'), isNull);
      expect(ApiClient.parseSessionCookie(null), isNull);
    });
  });
}
