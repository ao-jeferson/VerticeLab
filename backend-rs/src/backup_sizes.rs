//! Tamanho das pastas de um app, igual a app/app_backup.py::_probe e sizes.
//! O script roda num auxiliar (mesma imagem do painel), com as pastas montadas em /d/<chave> só leitura.
//! Aqui: o script, a configuração do auxiliar e a leitura da saída. A chamada ao Docker fica em quem usa.

use serde_json::{json, Map, Value};

/// Mesmo texto de app/app_backup.py::PROBE. Cada pasta sai como "chave tamanho blocos tamanho_do_bloco".
pub const PROBE: &str = r#"
for path in /d/*; do
  size=$(timeout "$1" nice -n 19 du -sx --block-size=1 -- "$path" 2>/dev/null | tail -n 1 | cut -f 1)
  echo "$(basename "$path") ${size:--} $(stat -f -c '%a %S' "$path")"
done
"#;

/// Configuração do auxiliar que mede as pastas. `pastas` são (chave, origem) como em app_folders:
/// a origem é o caminho do host ou o nome do volume, e vai para /d/<chave> só leitura.
pub fn configura(pastas: &[(String, String, bool)], segundos: u64) -> Value {
    let mut volumes = Map::new();
    for (chave, origem, volume) in pastas {
        let _ = volume; // volume nomeado e pasta do host seguem a mesma montagem
        volumes.insert(origem.clone(), json!({ "bind": format!("/d/{chave}"), "mode": "ro" }));
    }
    json!({
        "entrypoint": ["sh"],
        "command": ["-c", PROBE, "probe", segundos.to_string()],
        "network_mode": "none",
        "environment": {},
        "mounts": [],
        "tmpfs": {},
        "read_only": true,
        "security_opt": ["no-new-privileges"],
        "cap_drop": ["ALL"],
        "cap_add": ["DAC_READ_SEARCH"],
        "devices": [],
        "volumes": volumes,
        "pid_mode": null,
        "privileged": false,
    })
}

/// App a que o nome se refere: projeto do Compose ou container (igual a app_backup.resolve).
pub fn resolve(nome: &str, containers: &[Value]) -> Option<String> {
    let apps = crate::app_folders::by_app(containers);
    if apps.contains_key(nome) {
        return Some(nome.to_string());
    }
    for (app, membros) in &apps {
        for c in membros {
            let achou = c.get("Names").and_then(Value::as_array).map_or(false, |n| n.iter().any(|x| x.as_str() == Some(&format!("/{nome}"))));
            if achou {
                return Some(app.clone());
            }
        }
    }
    None
}

/// Lê a saída do script: {chave: {"size": int ou null, "free": bytes}}. Linha malformada é erro, como no Python.
pub fn interpreta(saida: &str) -> Result<Map<String, Value>, String> {
    let mut achados = Map::new();
    for linha in saida.lines() {
        let partes: Vec<&str> = linha.split_whitespace().collect();
        if partes.len() != 4 {
            return Err(format!("linha inesperada: {linha}"));
        }
        let tamanho: Value = if partes[1].chars().all(|c| c.is_ascii_digit()) && !partes[1].is_empty() {
            json!(partes[1].parse::<u64>().map_err(|e| e.to_string())?)
        } else {
            Value::Null
        };
        let blocos: u64 = partes[2].parse().map_err(|e: std::num::ParseIntError| e.to_string())?;
        let tamanho_bloco: u64 = partes[3].parse().map_err(|e: std::num::ParseIntError| e.to_string())?;
        achados.insert(partes[0].to_string(), json!({ "size": tamanho, "free": blocos * tamanho_bloco }));
    }
    Ok(achados)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn le_tamanho_e_espaco_livre() {
        let saida = "abc123 4096 100 4096\nxyz -  50 4096\n";
        let lido = interpreta(saida).unwrap();
        assert_eq!(lido["abc123"]["size"], 4096);
        assert_eq!(lido["abc123"]["free"], 409600);
        assert_eq!(lido["xyz"]["size"], Value::Null);
        assert_eq!(lido["xyz"]["free"], 204800);
    }

    #[test]
    fn linha_malformada_e_erro() {
        assert!(interpreta("so_uma_coisa\n").is_err());
    }

    #[test]
    fn configura_monta_cada_pasta_so_leitura() {
        let cfg = configura(&[("abc".into(), "/srv/dados".into(), false)], 60);
        assert_eq!(cfg["volumes"]["/srv/dados"]["bind"], "/d/abc");
        assert_eq!(cfg["volumes"]["/srv/dados"]["mode"], "ro");
        assert_eq!(cfg["cap_add"], json!(["DAC_READ_SEARCH"]));
        assert_eq!(cfg["command"][3], "60");
    }
}
