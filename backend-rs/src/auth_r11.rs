//! [R11] Preparo do segundo fator (TOTP) e dos códigos de recuperação, em Rust, com paridade
//! contra app/totp.py e app/auth.py. Lê o mesmo tests/fixtures/auth_r11_casos.json que
//! tests/test_auth_r11_parity.py.
//!
//! NÃO ESTÁ LIGADO: este módulo não é montado no roteador (main.rs) e nenhuma rota de
//! /api/auth/* passa por ele. O Python continua respondendo login, logout, /me, senha,
//! usuários, TOTP e recuperação. Ligar isto é um PR próprio, com paridade HTTP provada.

use hmac::{Hmac, Mac};
use sha1::Sha1;
use subtle::ConstantTimeEq;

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
    fn nao_esta_montado_no_roteador() {
        // Guarda: enquanto o PR de ligação não existir, nenhuma rota de auth pode aparecer aqui.
        let main = include_str!("main.rs");
        assert!(!main.contains("auth_r11::"));
        // /api/authelia é outra rota (ver authelia.rs), por isso o barra no fim.
        assert!(!main.contains(".route(\"/api/auth/"));
        assert!(!main.contains(".route(\"/api/auth\""));
    }
}
