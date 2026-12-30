/// Filtro da lista de apps: sem diferenciar maiúsculas e acentos, pelo nome e pela imagem.
List<T> filterApps<T>(List<T> items, String query, String Function(T) nameOf, String Function(T) detailOf) {
  final q = _fold(query.trim());
  if (q.isEmpty) return items;
  return items.where((item) => _fold(nameOf(item)).contains(q) || _fold(detailOf(item)).contains(q)).toList();
}

String _fold(String s) {
  const from = 'áàâãäéèêëíìîïóòôõöúùûüçÁÀÂÃÄÉÈÊËÍÌÎÏÓÒÔÕÖÚÙÛÜÇ';
  const to = 'aaaaaeeeeiiiiooooouuuucAAAAAEEEEIIIIOOOOOUUUUC';
  var out = s.toLowerCase();
  for (var i = 0; i < from.length; i++) {
    out = out.replaceAll(from[i], to[i]);
  }
  return out;
}
