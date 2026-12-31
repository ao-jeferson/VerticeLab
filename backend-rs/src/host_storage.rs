//! Metadados das pastas de app em /srv/stacks, igual a host_storage.metadata (só o que vem do auxiliar).
//! A unificação (unify_plan) fica para a próxima etapa: precisa de Docker e dos devices.
//! Fixture: tests/fixtures/storage_metadata_casos.json, gerada pelo Python com saída fixa.

use serde_json::{json, Value};

/// Igual a DEVICE_SCRIPT do Python: device de /srv/stacks e das pastas recebidas.
pub const SCRIPT_DISPOSITIVOS: &str = "stat -c \"%d\t%n\" /srv/stacks \"$@\" 2>/dev/null; exit 0";

/// Igual a META_SCRIPT do Python: uma linha por pasta de app em /srv/stacks.
pub const SCRIPT_METADADOS: &str = r#"
for d in /srv/stacks/*/; do
  [ -d "$d" ] || continue
  printf '%s\t%s\t%s\t%s\t%s\n' "$(basename "$d")" "$(stat -c '%U:%G' "$d")" "$(stat -c '%a' "$d")" "$(stat -c '%Y' "$d")" "$(du -sx -B1 "$d" 2>/dev/null | cut -f1)"
done
exit 0
"#;

/// Igual a metadata(): cada linha tem 5 campos separados por tabulação; o resto é descartado;
/// mtime e tamanho viram número só se forem dígitos. Ordenado pelo nome.
pub fn metadados(saida: &str) -> Vec<Value> {
    let mut itens: Vec<(String, Value)> = Vec::new();
    for linha in saida.split('\n') {
        let partes: Vec<&str> = linha.split('\t').collect();
        if partes.len() != 5 {
            continue;
        }
        let (nome, dono, perms, mtime, tamanho) = (partes[0], partes[1], partes[2], partes[3], partes[4]);
        let numero = |s: &str| -> Value {
            if !s.is_empty() && s.chars().all(|c| c.is_ascii_digit()) {
                s.parse::<i64>().map(|n| json!(n)).unwrap_or(Value::Null)
            } else {
                Value::Null
            }
        };
        itens.push((
            nome.to_string(),
            json!({
                "name": nome,
                "owner": dono,
                "perms": perms,
                "modified": numero(mtime),
                "size": numero(tamanho),
            }),
        ));
    }
    itens.sort_by(|a, b| a.0.cmp(&b.0));
    itens.into_iter().map(|(_, v)| v).collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn metadados_batem_com_o_python() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/storage_metadata_casos.json")).unwrap();
        let rust = metadados(f["saida"].as_str().unwrap());
        assert_eq!(Value::Array(rust), f["resultado"]);
    }
}
