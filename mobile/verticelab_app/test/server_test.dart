import 'package:flutter_test/flutter_test.dart';
import 'package:verticelab_app/server.dart';

void main() {
  test('IP sem esquema vira http e avisa que não é criptografado', () {
    final s = parseServerAddress('192.168.0.10:8000');
    expect(s.base.toString(), 'http://192.168.0.10:8000');
    expect(s.insecure, isTrue);
  });

  test('domínio com https não avisa', () {
    final s = parseServerAddress('https://painel.exemplo.com/');
    expect(s.base.toString(), 'https://painel.exemplo.com');
    expect(s.insecure, isFalse);
  });

  test('endereço vazio e esquema estranho são recusados com mensagem', () {
    expect(() => parseServerAddress('  '), throwsA(isA<FormatException>()));
    expect(() => parseServerAddress('ftp://x'), throwsA(isA<FormatException>()));
  });

  test('pega o cookie de sessão no meio de vários Set-Cookie', () {
    const header = 'other=1; Path=/, vl_session=abc123; HttpOnly; SameSite=Strict; Path=/';
    expect(sessionFromSetCookie(header, 'vl_session'), 'abc123');
  });

  test('sem cookie de sessão, devolve null', () {
    expect(sessionFromSetCookie('other=1; Path=/', 'vl_session'), isNull);
    expect(sessionFromSetCookie(null, 'vl_session'), isNull);
  });
}
