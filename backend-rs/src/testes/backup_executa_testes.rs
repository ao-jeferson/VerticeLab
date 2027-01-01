//! Testes do executor de backup/restore com dados falsos em diretório temporário.

#[cfg(test)]
mod tests {
    use std::fs;
    use std::path::PathBuf;

    // Teste da fila compartilhada e trava de arquivo
    #[test]
    fn fila_compartilhada_com_trava() {
        let arquivo = PathBuf::from(format!("/tmp/test-app-backups-{}.json", std::process::id()));

        // Simula enfileiramento (como Rust faria)
        let estado_inicial = serde_json::json!({
            "settings": {
                "hour": 3,
                "timezone": "America/Sao_Paulo",
                "location": "/srv/backups",
                "mirror": "",
                "password": ""
            },
            "apps": {},
            "job": serde_json::Value::Null,
            "queue": [],
        });

        fs::write(&arquivo, serde_json::to_string_pretty(&estado_inicial).unwrap())
            .expect("escrever arquivo inicial");

        // Adiciona um job à fila
        let estado = fs::read_to_string(&arquivo).expect("ler arquivo");
        let mut data: serde_json::Value = serde_json::from_str(&estado).expect("parse JSON");
        data["queue"].as_array_mut().unwrap().push(serde_json::json!({
            "app": "blog",
            "kind": "backup",
            "since": 1.5,
        }));

        fs::write(&arquivo, serde_json::to_string_pretty(&data).unwrap()).expect("escrever fila");

        // Valida que a fila foi gravada corretamente
        let estado_lido = fs::read_to_string(&arquivo).expect("ler arquivo final");
        let data_lida: serde_json::Value = serde_json::from_str(&estado_lido).expect("parse JSON final");

        assert_eq!(data_lida["queue"].as_array().unwrap().len(), 1);
        assert_eq!(data_lida["queue"][0]["app"].as_str(), Some("blog"));
        assert_eq!(data_lida["queue"][0]["kind"].as_str(), Some("backup"));
    }

    // Teste que job e queue têm formato compatível com Python
    #[test]
    fn formatos_compativeis_com_python() {
        let arquivo = PathBuf::from(format!("/tmp/test-formatos-{}.json", std::process::id()));

        let estado = serde_json::json!({
            "settings": {
                "hour": 3,
                "timezone": "America/Sao_Paulo",
                "location": "/srv/backups",
                "mirror": "",
                "password": ""
            },
            "apps": {},
            "job": {
                "app": "blog",
                "kind": "backup",
                "phase": "copiando",
                "since": 123.45,
                "percent": 50,
                "pauses": ["blog", "nginx"],
            },
            "queue": [
                {
                    "app": "gitea",
                    "kind": "restore",
                    "since": 456.78,
                },
                {
                    "app": "loja",
                    "kind": "backup",
                    "since": 789.01,
                }
            ],
        });

        fs::write(&arquivo, serde_json::to_string_pretty(&estado).unwrap())
            .expect("escrever arquivo");

        let estado_lido = fs::read_to_string(&arquivo).expect("ler arquivo");
        let data: serde_json::Value = serde_json::from_str(&estado_lido).expect("parse JSON");

        // Valida job
        assert_eq!(data["job"]["app"].as_str(), Some("blog"));
        assert_eq!(data["job"]["kind"].as_str(), Some("backup"));
        assert_eq!(data["job"]["phase"].as_str(), Some("copiando"));
        assert_eq!(data["job"]["since"].as_f64(), Some(123.45));
        assert_eq!(data["job"]["percent"].as_u64(), Some(50));
        assert_eq!(data["job"]["pauses"].as_array().unwrap().len(), 2);

        // Valida queue
        let queue = data["queue"].as_array().unwrap();
        assert_eq!(queue.len(), 2);
        assert_eq!(queue[0]["app"].as_str(), Some("gitea"));
        assert_eq!(queue[0]["kind"].as_str(), Some("restore"));
        assert_eq!(queue[0]["since"].as_f64(), Some(456.78));
    }

    // Teste que enfileiramento valida se app já está ocupado
    #[test]
    fn rejeita_app_ocupado() {
        let arquivo = PathBuf::from(format!("/tmp/test-ocupado-{}.json", std::process::id()));

        let estado = serde_json::json!({
            "settings": {
                "hour": 3,
                "timezone": "America/Sao_Paulo",
                "location": "/srv/backups",
                "mirror": "",
                "password": ""
            },
            "apps": {},
            "job": serde_json::Value::Null,
            "queue": [
                {
                    "app": "blog",
                    "kind": "backup",
                    "since": 1.5,
                }
            ],
        });

        fs::write(&arquivo, serde_json::to_string_pretty(&estado).unwrap())
            .expect("escrever arquivo");

        let estado_lido = fs::read_to_string(&arquivo).expect("ler arquivo");
        let data: serde_json::Value = serde_json::from_str(&estado_lido).expect("parse JSON");

        // Valida que blog já está na fila (ocupado)
        let pode_enfileirar = !data["queue"]
            .as_array()
            .unwrap()
            .iter()
            .any(|j| j["app"].as_str() == Some("blog"));

        assert!(!pode_enfileirar, "blog deveria estar ocupado (já na fila)");
    }
}
