import 'package:flutter_test/flutter_test.dart';
import 'package:verticelab_app/apps_filter.dart';

void main() {
  const apps = ['Nextcloud', 'calibre-web', 'Vaultwarden', 'Gitea'];
  String name(String a) => a;
  String detail(String a) => 'imagem/$a';

  test('busca vazia mostra tudo', () {
    expect(filterApps(apps, '  ', name, detail), apps);
  });

  test('ignora maiúsculas e acentos', () {
    expect(filterApps(apps, 'CALIBRE', name, detail), ['calibre-web']);
    expect(filterApps(['Caçamba'], 'cacamba', name, detail), ['Caçamba']);
  });

  test('também procura pela imagem', () {
    expect(filterApps(apps, 'vaultwarden', name, detail), ['Vaultwarden']);
  });

  test('sem resultado devolve lista vazia', () {
    expect(filterApps(apps, 'xyz', name, detail), isEmpty);
  });
}
