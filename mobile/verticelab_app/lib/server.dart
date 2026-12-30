/// Regras puras do app: endereço do servidor e cookie de sessão. Sem Flutter, para testar sem emulador.

class ServerAddress {
  /// Endereço já normalizado, sem barra no fim, ex.: http://192.168.0.10:8000.
  final Uri base;

  /// Verdadeiro quando a conexão não é criptografada. A tela avisa; o acesso por IP é permitido.
  final bool insecure;

  const ServerAddress(this.base, this.insecure);
}

/// Aceita IP ou domínio, com ou sem esquema e porta. Sem esquema, usa http (acesso local por IP).
/// Lança FormatException com mensagem para o usuário quando não der para entender o endereço.
ServerAddress parseServerAddress(String input) {
  var text = input.trim();
  if (text.isEmpty) {
    throw const FormatException('Informe o endereço do servidor.');
  }
  if (!text.contains('://')) {
    text = 'http://$text';
  }
  final uri = Uri.tryParse(text);
  if (uri == null || uri.host.isEmpty) {
    throw const FormatException('Endereço inválido. Use IP ou domínio, como 192.168.0.10:8000.');
  }
  if (uri.scheme != 'http' && uri.scheme != 'https') {
    throw const FormatException('Use http:// ou https://.');
  }
  final clean = Uri(
    scheme: uri.scheme,
    host: uri.host,
    port: uri.hasPort ? uri.port : null,
  );
  return ServerAddress(clean, uri.scheme == 'http');
}

/// Pega o valor do cookie de sessão de um cabeçalho Set-Cookie. Null se não houver.
String? sessionFromSetCookie(String? header, String cookieName) {
  if (header == null || header.isEmpty) return null;
  for (final part in header.split(RegExp(r',(?=\s*[A-Za-z0-9_\-]+=)'))) {
    final pair = part.split(';').first.trim();
    final eq = pair.indexOf('=');
    if (eq <= 0) continue;
    if (pair.substring(0, eq) == cookieName) {
      final value = pair.substring(eq + 1);
      return value.isEmpty ? null : value;
    }
  }
  return null;
}
