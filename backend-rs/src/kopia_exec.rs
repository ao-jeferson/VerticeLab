//! Configuração do auxiliar que roda o CLI do Kopia, igual a app/kopia.py::Repository._run.
//! Só monta a configuração e garante que a senha fica no ambiente, nunca nos argumentos.
//! A chamada ao Docker e a leitura da saída ficam com quem usa (ver kopia_lista::interpreta).

use serde_json::{json, Value};

/// Mesmo nome de app/kopia.py::CONTAINER: o auxiliar usa a imagem desse contêiner.
pub const CONTAINER: &str = "verticelab-kopia";
/// Mesma pasta de configuração de app/kopia.py::CONFIG_DIR.
pub const CONFIG_DIR: &str = "/srv/stacks/kopia/config";
pub const LABEL: &str = "verticelab.helper";

/// Argumentos do CLI, sem segredo: o config-file do repositório e o que foi pedido.
pub fn argumentos_do_cli(nome_do_repositorio: &str, args: &[&str]) -> Vec<String> {
    let mut saida = vec![
        "/bin/kopia".to_string(),
        format!("--config-file=/app/config/{nome_do_repositorio}.config"),
    ];
    saida.extend(args.iter().map(|a| a.to_string()));
    saida
}

/// Configuração do auxiliar: senha só no ambiente (KOPIA_PASSWORD), repositório em /repo e a pasta de
/// configuração em /app/config, sem rede, com DAC_OVERRIDE e tmpfs para os arquivos provisórios.
pub fn configura(nome_do_repositorio: &str, senha: &str, localizacao: &str, args: &[&str]) -> Value {
    let comando = argumentos_do_cli(nome_do_repositorio, args);
    let (entrada, resto) = comando.split_first().map(|(e, r)| (e.clone(), r.to_vec())).unwrap_or_default();
    json!({
        "entrypoint": [entrada],
        "command": resto,
        "labels": {LABEL: "<dono>"},
        "network_mode": "none",
        "environment": {
            "KOPIA_PASSWORD": senha,
            "KOPIA_LOG_DIR": "/tmp/log",
            "KOPIA_CACHE_DIRECTORY": format!("/app/config/{nome_do_repositorio}-cache"),
            "KOPIA_CHECK_FOR_UPDATES": "false",
        },
        "volumes": {
            CONFIG_DIR: { "bind": "/app/config", "mode": "rw" },
            localizacao: { "bind": "/repo", "mode": "rw" },
        },
        "tmpfs": { "/tmp": "", "/apps": "" },
        "read_only": false,
        "security_opt": ["no-new-privileges"],
        "cap_drop": ["ALL"],
        "cap_add": ["DAC_OVERRIDE"],
        "devices": [],
        "pid_mode": null,
        "privileged": false,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn senha_fica_so_no_ambiente_e_nunca_nos_argumentos() {
        let cfg = configura("verticelab", "segredo-de-teste", "/srv/backups", &["snapshot", "list", "--all", "--json"]);
        let texto_dos_argumentos = serde_json::to_string(&cfg["command"]).unwrap() + &cfg["entrypoint"].to_string();
        assert!(!texto_dos_argumentos.contains("segredo-de-teste"));
        assert_eq!(cfg["environment"]["KOPIA_PASSWORD"], "segredo-de-teste");
    }

    #[test]
    fn comando_segue_o_python() {
        let cfg = configura("verticelab", "x", "/srv/backups", &["snapshot", "list"]);
        assert_eq!(cfg["entrypoint"], json!(["/bin/kopia"]));
        assert_eq!(cfg["command"], json!(["--config-file=/app/config/verticelab.config", "snapshot", "list"]));
        assert_eq!(cfg["network_mode"], "none");
        assert_eq!(cfg["volumes"]["/srv/backups"]["bind"], "/repo");
        assert_eq!(cfg["cap_add"], json!(["DAC_OVERRIDE"]));
    }
}
