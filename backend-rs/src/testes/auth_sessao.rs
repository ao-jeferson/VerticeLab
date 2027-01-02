//! [R11] Prova local das leituras de sessão no Rust (GET /api/auth/me e GET /api/auth/totp), contra as
//! respostas do Python gravadas em tests/fixtures/auth_r11_casos.json (seção "http"). A paridade HTTP real
//! só roda no CI, quando a família de auth tiver PR (decisão do coordenador, 2026-12-31).

use crate::auth::{hash_password, Auth};
use crate::{me_resposta, totp_status_resposta};
use serde_json::{json, Value};
use std::{fs, path::PathBuf};

fn fixture() -> Value {
    serde_json::from_str(include_str!("../../../tests/fixtures/auth_r11_casos.json")).unwrap()
}

fn passo<'a>(http: &'a Value, nome: &str) -> &'a Value {
    http["passos"].as_array().unwrap().iter().find(|p| p["nome"] == nome).unwrap()
}

/// Cria auth.json e sessions.json temporários. `com_totp` liga o segundo fator de jef, como depois do passo 19.
fn ambiente(com_totp: bool) -> (Auth, PathBuf) {
    let http = &fixture()["http"];
    // Nome único por chamada: os testes rodam em paralelo e não podem dividir a mesma pasta.
    let agora = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap().as_nanos();
    let dir = std::env::temp_dir().join(format!("vl-r11-sessao-{}-{}-{}", std::process::id(), com_totp, agora));
    let _ = fs::remove_dir_all(&dir);
    fs::create_dir_all(&dir).unwrap();
    let mut users = serde_json::Map::new();
    for (nome, dados) in http["estado_inicial"].as_object().unwrap() {
        let senha = http["senhas_de_teste"][nome].as_str().unwrap();
        let mut conta = json!({
            "password": hash_password(senha),
            "role": dados["role"],
            "must_change_password": false,
            "created_at": dados["created_at"],
            "language": dados["language"],
        });
        if com_totp && nome == "jef" {
            conta["totp"] = json!({"secret": http["segredo"], "last_counter": http["contador"], "recovery": []});
        }
        users.insert(nome.clone(), conta);
    }
    let auth_path = dir.join("auth.json");
    fs::write(&auth_path, json!({ "users": users }).to_string()).unwrap();
    let sess_path = dir.join("sessions.json");
    let mut sessoes = serde_json::Map::new();
    for (token, usuario) in [("token-admin-r11", "jef"), ("token-comum-r11", "ana")] {
        sessoes.insert(
            format!("{:x}", <sha2::Sha256 as sha2::Digest>::digest(token.as_bytes())),
            json!([usuario, 4_102_444_800.0]),
        );
    }
    fs::write(&sess_path, Value::Object(sessoes).to_string()).unwrap();
    (Auth::new(auth_path, sess_path), dir)
}

#[test]
fn me_bate_com_o_python_nos_passos_do_fixture() {
    let (auth, dir) = ambiente(false);
    let http = &fixture()["http"];
    let (s, corpo) = me_resposta(&auth, Some("token-admin-r11"));
    assert_eq!(s.as_u16() as u64, passo(http, "me_admin")["status"].as_u64().unwrap());
    assert_eq!(corpo, passo(http, "me_admin")["corpo"]);
    let (s, corpo) = me_resposta(&auth, Some("token-falso-r11"));
    assert_eq!(s.as_u16() as u64, passo(http, "me_com_token_falso")["status"].as_u64().unwrap());
    assert_eq!(corpo, passo(http, "me_com_token_falso")["corpo"]);
    let (s, corpo) = me_resposta(&auth, None);
    assert_eq!(s.as_u16() as u64, passo(http, "me_sem_sessao")["status"].as_u64().unwrap());
    assert_eq!(corpo, passo(http, "me_sem_sessao")["corpo"]);
    let _ = fs::remove_dir_all(dir);
}

#[test]
fn totp_bate_com_o_python_com_e_sem_segundo_fator() {
    let http = &fixture()["http"];
    let (auth, dir) = ambiente(false);
    let (_, corpo) = totp_status_resposta(&auth, Some("token-comum-r11"));
    assert_eq!(corpo, passo(http, "totp_status_inicial")["corpo"]);
    let _ = fs::remove_dir_all(dir);
    let (auth, dir) = ambiente(true);
    let (_, corpo) = totp_status_resposta(&auth, Some("token-admin-r11"));
    assert_eq!(corpo, passo(http, "totp_status_ativo")["corpo"]);
    let (s, corpo) = totp_status_resposta(&auth, None);
    assert_eq!(s.as_u16() as u64, 401);
    assert_eq!(corpo, json!({"detail": "Não autenticado."}));
    let _ = fs::remove_dir_all(dir);
}
