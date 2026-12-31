// Limpar a apresentação do log [C5]: guarda o retrato das linhas no
// momento da limpeza e mostra só o que veio depois. Não apaga nada no
// container. A janela é deslizante (tail), então a comparação procura a
// maior sobreposição entre o fim do retrato e o começo das linhas atuais.
export function linesAfterClear(lines, snapshot) {
  if (!snapshot?.length) return lines ?? [];
  if (!lines?.length) return [];
  const max = Math.min(lines.length, snapshot.length);
  for (let k = max; k > 0; k--) {
    let same = true;
    for (let i = 0; i < k; i++) {
      if (lines[i] !== snapshot[snapshot.length - k + i]) { same = false; break; }
    }
    if (same) return lines.slice(k);
  }
  // Sem sobreposição: o log girou por inteiro ou o container reiniciou;
  // tudo que está aí é novo em relação à limpeza.
  return lines;
}
