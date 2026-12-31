//! [R11] Preparo do segundo fator (TOTP) e dos códigos de recuperação, em Rust, com paridade
//! contra app/totp.py e app/auth.py. Lê o mesmo tests/fixtures/auth_r11_casos.json que
//! tests/test_auth_r11_parity.py.
//!
//! NÃO ESTÁ LIGADO: este módulo não é montado no roteador (main.rs) e nenhuma rota de
//! /api/auth/* passa por ele. O Python continua respondendo login, logout, /me, senha,
//! usuários, TOTP e recuperação. Ligar isto é um PR próprio, com paridade HTTP provada.

use hmac::{Hmac, Mac};
use sha1::Sha1;
use sha2::{Digest, Sha256};
use std::collections::HashMap;
use subtle::ConstantTimeEq;

/// Mesmo LOCK_WINDOW e LOCK_MAX_FAILURES de app/auth.py.
pub const JANELA_BLOQUEIO: f64 = 300.0;
pub const LIMITE_FALHAS: usize = 5;

/// Chave gravada em sessions.json: sha256 do token, em hex (como _key em app/auth.py).
pub fn chave_sessao(token: &str) -> String {
    Sha256::digest(token.as_bytes()).iter().map(|b| format!("{:02x}", b)).collect()
}

/// Sessões salvas: chave -> (usuário, expira em segundos). Só entram as válidas e não expiradas,
/// como _load_sessions. Entrada que não é [usuário, expira] é descartada.
pub fn carrega_sessoes(json: &str, agora: f64) -> HashMap<String, (String, f64)> {
    let mut saida = HashMap::new();
    let Ok(serde_json::Value::Object(itens)) = serde_json::from_str::<serde_json::Value>(json) else {
        return saida;
    };
    for (chave, item) in itens {
        let serde_json::Value::Array(par) = item else { continue };
        if par.len() != 2 {
            continue;
        }
        let (Some(usuario), Some(expira)) = (par[0].as_str(), par[1].as_f64()) else { continue };
        if expira > agora {
            saida.insert(chave, (usuario.to_string(), expira));
        }
    }
    saida
}

/// Usuário da sessão do token, se ainda não venceu. Mesma regra de user_from_token.
pub fn usuario_da_sessao(sessoes: &HashMap<String, (String, f64)>, token: &str, agora: f64) -> Option<String> {
    let (usuario, expira) = sessoes.get(&chave_sessao(token))?;
    (agora < *expira).then(|| usuario.clone())
}

/// Bloqueado se houver LIMITE_FALHAS falhas nos últimos JANELA_BLOQUEIO segundos (is_locked).
pub fn bloqueado(falhas: &[f64], agora: f64) -> bool {
    falhas.iter().filter(|t| agora - **t < JANELA_BLOQUEIO).count() >= LIMITE_FALHAS
}

pub const PERIODO: i64 = 30;
pub const DIGITOS: usize = 6;
/// Aceita o passo anterior e o seguinte, como WINDOW em app/totp.py.
const JANELA: i64 = 1;

/// Decodifica base32 sem preenchimento, sem diferenciar maiúsculas (como app/totp.py).
pub fn decodifica_base32(segredo: &str) -> Option<Vec<u8>> {
    const ALFABETO: &[u8] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
    let mut bits: u32 = 0;
    let mut quantos: u32 = 0;
    let mut saida = Vec::new();
    for c in segredo.bytes().filter(|b| *b != b'=') {
        let c = c.to_ascii_uppercase();
        let valor = ALFABETO.iter().position(|a| *a == c)? as u32;
        bits = (bits << 5) | valor;
        quantos += 5;
        if quantos >= 8 {
            quantos -= 8;
            saida.push(((bits >> quantos) & 0xFF) as u8);
        }
    }
    Some(saida)
}

/// Código de 6 dígitos do contador (RFC 4226, SHA-1). None se o segredo não for base32.
pub fn codigo_em(segredo: &str, contador: i64) -> Option<String> {
    let chave = decodifica_base32(segredo)?;
    let mut mac = Hmac::<Sha1>::new_from_slice(&chave).ok()?;
    mac.update(&(contador as u64).to_be_bytes());
    let digest = mac.finalize().into_bytes();
    let deslocamento = (digest[digest.len() - 1] & 0x0F) as usize;
    let valor = u32::from_be_bytes([
        digest[deslocamento],
        digest[deslocamento + 1],
        digest[deslocamento + 2],
        digest[deslocamento + 3],
    ]) & 0x7FFF_FFFF;
    let resto = valor % 10u32.pow(DIGITOS as u32);
    Some(format!("{:0width$}", resto, width = DIGITOS))
}

/// Contador que bateu, ou None. Contadores já usados (<= ultimo) são recusados (replay).
/// Mesma regra de app/totp.py:verify.
pub fn verifica(segredo: &str, codigo: &str, ultimo: i64, agora: i64) -> Option<i64> {
    let limpo: String = codigo.trim().chars().filter(|c| *c != ' ').collect();
    if limpo.len() != DIGITOS || !limpo.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    let base = agora.div_euclid(PERIODO);
    for contador in (base - JANELA)..=(base + JANELA) {
        if contador <= ultimo {
            continue;
        }
        let esperado = codigo_em(segredo, contador)?;
        if bool::from(esperado.as_bytes().ct_eq(limpo.as_bytes())) {
            return Some(contador);
        }
    }
    None
}

#[cfg(test)]
mod testes {
    use super::*;
    use serde_json::Value;

    fn casos() -> Value {
        serde_json::from_str(include_str!("../../tests/fixtures/auth_r11_casos.json")).unwrap()
    }

    #[test]
    fn totp_bate_com_o_python_nos_casos_do_fixture() {
        for caso in casos()["totp"].as_array().unwrap() {
            let nome = caso["nome"].as_str().unwrap();
            let got = verifica(
                caso["segredo"].as_str().unwrap(),
                caso["codigo"].as_str().unwrap(),
                caso["ultimo_contador"].as_i64().unwrap(),
                caso["agora"].as_i64().unwrap(),
            );
            let esperado = caso["esperado"].as_i64();
            assert_eq!(got, esperado, "caso {nome}");
        }
    }

    #[test]
    fn rfc6238_vetores_oficiais() {
        let segredo = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ";
        assert_eq!(codigo_em(segredo, 59 / 30).as_deref(), Some("287082"));
        assert_eq!(codigo_em(segredo, 1111111109 / 30).as_deref(), Some("081804"));
    }

    #[test]
    fn hash_do_python_e_aceito_pela_verificacao_de_senha_do_rust() {
        let senha = &casos()["senha"];
        let hash = senha["hash_python"].as_str().unwrap();
        assert!(crate::auth::verify_password(senha["senha"].as_str().unwrap(), hash));
        assert!(!crate::auth::verify_password(senha["errada"].as_str().unwrap(), hash));
    }

    #[test]
    fn sessao_e_bloqueio_batem_com_o_python() {
        let caso = &casos()["sessao"];
        let agora = caso["agora"].as_f64().unwrap();
        let carregadas = carrega_sessoes(&caso["arquivo"].to_string(), agora);
        let mut esperado: Vec<(String, String)> = caso["validas"]
            .as_object()
            .unwrap()
            .iter()
            .map(|(k, v)| (k.clone(), v.as_str().unwrap().to_string()))
            .collect();
        let mut obtido: Vec<(String, String)> = carregadas.iter().map(|(k, (u, _))| (k.clone(), u.clone())).collect();
        esperado.sort();
        obtido.sort();
        assert_eq!(obtido, esperado);
        for t in caso["tokens"].as_array().unwrap() {
            let got = usuario_da_sessao(&carregadas, t["token"].as_str().unwrap(), agora);
            assert_eq!(got.as_deref(), t["usuario"].as_str(), "token {}", t["token"]);
        }
        for c in casos()["bloqueio"].as_array().unwrap() {
            let agora = c["agora"].as_f64().unwrap();
            let falhas: Vec<f64> = c["falhas_segundos_atras"].as_array().unwrap().iter()
                .map(|s| agora - s.as_f64().unwrap()).collect();
            assert_eq!(bloqueado(&falhas, agora), c["bloqueado"].as_bool().unwrap(), "caso {}", c["nome"]);
        }
    }

    #[test]
    fn nao_esta_montado_no_roteador() {
        // Guarda: enquanto o PR de ligação não existir, nenhuma rota de auth pode aparecer aqui.
        let main = include_str!("main.rs");
        assert!(!main.contains("auth_r11::"));
        // /api/authelia é outra rota (ver authelia.rs), por isso o barra no fim.
        assert!(!main.contains(".route(\"/api/auth/"));
        assert!(!main.contains(".route(\"/api/auth\""));
    }
}
