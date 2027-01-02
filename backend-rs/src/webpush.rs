//! Web Push, igual a app/notify.py::_send_push (pywebpush): cifra aes128gcm (RFC 8291) e assina o VAPID (ES256).
//! Lê o mesmo tests/fixtures/webpush_casos.json que tests/test_webpush_parity.py (o corpo cifrado tem de ser igual byte a byte).
//! Ainda não é chamado: o avaliador continua no Python até o último PR de canal (ver avaliador.rs).
#![allow(dead_code)]

use aes_gcm::{
    aead::{Aead, KeyInit},
    Aes128Gcm, Nonce,
};
use base64::{engine::general_purpose::URL_SAFE_NO_PAD as B64, Engine};
use hkdf::Hkdf;
use p256::{
    ecdsa::{signature::Signer, Signature, SigningKey},
    elliptic_curve::sec1::ToEncodedPoint,
    pkcs8::DecodePrivateKey,
    PublicKey, SecretKey,
};
use serde_json::{json, Value};
use sha2::Sha256;
use std::time::Duration;

const RS: u32 = 4096;

pub enum PushErro {
    /// 404/410: o navegador cancelou a inscrição; o Python tira da lista.
    Cancelada,
    /// Outro código HTTP: o Python engole esse erro (conta como enviado), então o despacho também.
    Http(u16),
    Outro(String),
}

fn hk_err(_: hkdf::InvalidLength) -> String {
    "hkdf".into()
}

/// Corpo cifrado aes128gcm. salt e a chave efêmera (as_secret) são passados de fora para o teste reproduzir o Python.
pub fn encrypt_with(as_secret: &SecretKey, salt: &[u8; 16], ua_public: &[u8], auth: &[u8], plaintext: &[u8]) -> Result<Vec<u8>, String> {
    let ua = PublicKey::from_sec1_bytes(ua_public).map_err(|e| e.to_string())?;
    let as_pub = as_secret.public_key().to_encoded_point(false);
    let shared = p256::ecdh::diffie_hellman(as_secret.to_nonzero_scalar(), ua.as_affine());

    let mut key_info = b"WebPush: info\0".to_vec();
    key_info.extend_from_slice(ua_public);
    key_info.extend_from_slice(as_pub.as_bytes());
    let mut ikm = [0u8; 32];
    Hkdf::<Sha256>::new(Some(auth), shared.raw_secret_bytes())
        .expand(&key_info, &mut ikm)
        .map_err(hk_err)?;

    let prk = Hkdf::<Sha256>::new(Some(salt), &ikm);
    let mut cek = [0u8; 16];
    prk.expand(b"Content-Encoding: aes128gcm\0", &mut cek).map_err(hk_err)?;
    let mut nonce = [0u8; 12];
    prk.expand(b"Content-Encoding: nonce\0", &mut nonce).map_err(hk_err)?;

    let mut record = plaintext.to_vec();
    record.push(2); // delimitador do último registro
    let cifrado = Aes128Gcm::new(&cek.into())
        .encrypt(Nonce::from_slice(&nonce), record.as_slice())
        .map_err(|e| e.to_string())?;

    let mut body = salt.to_vec();
    body.extend_from_slice(&RS.to_be_bytes());
    body.push(as_pub.as_bytes().len() as u8);
    body.extend_from_slice(as_pub.as_bytes());
    body.extend_from_slice(&cifrado);
    Ok(body)
}

/// Igual a json.dumps({"title": "VerticeLab", "body": text}) do Python:
/// espaços depois de ":" e ",", e fora do ASCII escapado como \\uXXXX
/// (ensure_ascii). Sem isso o corpo cifrado sai de outro tamanho.
pub fn payload(text: &str) -> String {
    let mut corpo = String::from("{\"title\": \"VerticeLab\", \"body\": \"");
    for c in text.chars() {
        match c {
            '"' => corpo.push_str("\\\""),
            '\\' => corpo.push_str("\\\\"),
            '\n' => corpo.push_str("\\n"),
            '\r' => corpo.push_str("\\r"),
            '\t' => corpo.push_str("\\t"),
            '\u{08}' => corpo.push_str("\\b"),
            '\u{0c}' => corpo.push_str("\\f"),
            c if (c as u32) < 0x20 || (c as u32) >= 0x7f => {
                let n = c as u32;
                if n > 0xffff {
                    let v = n - 0x10000;
                    corpo.push_str(&format!("\\u{:04x}\\u{:04x}", 0xd800 + (v >> 10), 0xdc00 + (v & 0x3ff)));
                } else {
                    corpo.push_str(&format!("\\u{n:04x}"));
                }
            }
            c => corpo.push(c),
        }
    }
    corpo.push_str("\"}");
    corpo
}

/// Chave VAPID guardada pelo Python: PEM em PKCS#8 (ou SEC1).
pub fn load_vapid(pem: &str) -> Result<SecretKey, String> {
    SecretKey::from_pkcs8_pem(pem)
        .or_else(|_| p256::SecretKey::from_sec1_pem(pem))
        .map_err(|e| format!("chave VAPID inválida: {e}"))
}

/// Par VAPID novo, como notify.ensure_vapid (py_vapid): PEM PKCS#8 sem senha e a pública sem compressão em base64url.
/// O PEM volta só para ser gravado no notifications.json; nunca vai para resposta nem log.
pub fn gera_vapid() -> Result<(String, String), String> {
    use p256::pkcs8::{EncodePrivateKey, LineEnding};
    let chave = SecretKey::random(&mut rand::rngs::OsRng);
    let pem = chave.to_pkcs8_pem(LineEnding::LF).map_err(|_| "não foi possível gerar a chave VAPID".to_string())?;
    let publica = B64.encode(chave.public_key().to_encoded_point(false).as_bytes());
    Ok((pem.to_string(), publica))
}

/// Origem do endereço do navegador (aud do VAPID): esquema, host e porta.
pub fn origin(endpoint: &str) -> Result<String, String> {
    let url = url::Url::parse(endpoint).map_err(|e| e.to_string())?;
    let host = url.host_str().ok_or("endereço sem host")?;
    Ok(match url.port() {
        Some(port) => format!("{}://{host}:{port}", url.scheme()),
        None => format!("{}://{host}", url.scheme()),
    })
}

pub fn vapid_header(endpoint: &str, key: &SecretKey, subject: &str, now: u64) -> Result<String, String> {
    let header = B64.encode(br#"{"typ":"JWT","alg":"ES256"}"#);
    let claims = B64.encode(json!({"aud": origin(endpoint)?, "exp": now + 12 * 3600, "sub": subject}).to_string());
    let entrada = format!("{header}.{claims}");
    let signing = SigningKey::from_bytes(&key.to_bytes()).map_err(|e| e.to_string())?;
    let assinatura: Signature = signing.sign(entrada.as_bytes());
    let token = format!("{entrada}.{}", B64.encode(assinatura.to_bytes()));
    let publica = B64.encode(key.public_key().to_encoded_point(false).as_bytes());
    Ok(format!("vapid t={token}, k={publica}"))
}

/// Envia a uma inscrição. sub é um item de subscriptions em notifications.json.
pub async fn send_push(
    client: &reqwest::Client,
    sub: &Value,
    vapid_pem: &str,
    subject: &str,
    text: &str,
    now: u64,
) -> Result<(), PushErro> {
    let endpoint = sub["endpoint"].as_str().unwrap_or("");
    let p256dh = B64.decode(sub["keys"]["p256dh"].as_str().unwrap_or("")).map_err(|e| PushErro::Outro(e.to_string()))?;
    let auth = B64.decode(sub["keys"]["auth"].as_str().unwrap_or("")).map_err(|e| PushErro::Outro(e.to_string()))?;
    let key = load_vapid(vapid_pem).map_err(PushErro::Outro)?;
    let as_secret = SecretKey::random(&mut rand::rngs::OsRng);
    let mut salt = [0u8; 16];
    rand::RngCore::fill_bytes(&mut rand::rngs::OsRng, &mut salt);
    let body = encrypt_with(&as_secret, &salt, &p256dh, &auth, payload(text).as_bytes()).map_err(PushErro::Outro)?;
    let authorization = vapid_header(endpoint, &key, subject, now).map_err(PushErro::Outro)?;
    let resp = client
        .post(endpoint)
        .header("Authorization", authorization)
        .header("Content-Encoding", "aes128gcm")
        .header("TTL", "0")
        .header("Content-Type", "application/octet-stream")
        .body(body)
        .timeout(Duration::from_secs(10))
        .send()
        .await
        .map_err(|e| PushErro::Outro(e.to_string()))?;
    match resp.status().as_u16() {
        201 | 200 => Ok(()),
        404 | 410 => Err(PushErro::Cancelada),
        outro => Err(PushErro::Http(outro)),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn escalar(hex: &str) -> SecretKey {
        let bytes = hex::decode(hex.trim_start_matches("0x")).unwrap();
        SecretKey::from_slice(&bytes).unwrap()
    }

    #[test]
    fn corpo_cifrado_bate_byte_a_byte_com_o_python() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/webpush_casos.json")).unwrap();
        for caso in casos {
            let nome = caso["nome"].as_str().unwrap();
            if let Some(pem) = caso.get("vapid_pem").and_then(|v| v.as_str()) {
                let chave = load_vapid(pem).unwrap();
                let header = vapid_header("https://push.exemplo.net/x", &chave, "mailto:admin@verticelab.local", 1_767_100_000).unwrap();
                assert!(header.starts_with("vapid t="), "{nome}");
                continue;
            }
            let as_secret = escalar(caso["as_escalar"].as_str().unwrap());
            let ua_public = B64.decode(caso["ua_publica"].as_str().unwrap()).unwrap();
            let auth = B64.decode(caso["auth"].as_str().unwrap()).unwrap();
            let salt: [u8; 16] = B64.decode(caso["salt"].as_str().unwrap()).unwrap().try_into().unwrap();
            let corpo = encrypt_with(&as_secret, &salt, &ua_public, &auth, caso["texto"].as_str().unwrap().as_bytes()).unwrap();
            assert_eq!(B64.encode(&corpo), caso["corpo"].as_str().unwrap(), "{nome}");
        }
    }

    #[test]
    fn payload_bate_com_o_json_dumps_do_python() {
        assert_eq!(
            payload("Teste de notificação do VerticeLab."),
            "{\"title\": \"VerticeLab\", \"body\": \"Teste de notifica\\u00e7\\u00e3o do VerticeLab.\"}"
        );
        assert_eq!(payload("a\"b\\c\nd"), "{\"title\": \"VerticeLab\", \"body\": \"a\\\"b\\\\c\\nd\"}");
    }

    #[test]
    fn vapid_gerado_se_le_de_volta_e_a_publica_bate() {
        let (pem, publica) = gera_vapid().unwrap();
        assert!(pem.starts_with("-----BEGIN PRIVATE KEY-----\n"), "PKCS#8 como o py_vapid");
        let chave = load_vapid(&pem).unwrap();
        let bruta = B64.decode(&publica).unwrap();
        assert_eq!(bruta.len(), 65);
        assert_eq!(bruta[0], 4, "ponto sem compressão, como X962 UncompressedPoint");
        assert_eq!(bruta, chave.public_key().to_encoded_point(false).as_bytes());
        assert!(!publica.contains('='));
        assert_ne!(gera_vapid().unwrap().0, pem, "cada chamada gera um par novo");
    }

    #[test]
    fn vapid_assinado_verifica_com_a_chave_publica() {
        use p256::ecdsa::{signature::Verifier, VerifyingKey};
        let key = escalar("0x5555555555555555555555555555555555555555555555555555555555555555");
        let header = vapid_header("https://push.exemplo.net/abc123", &key, "mailto:admin@verticelab.local", 1_767_100_000).unwrap();
        let token = header.strip_prefix("vapid t=").unwrap().split(", k=").next().unwrap();
        let partes: Vec<&str> = token.split('.').collect();
        let entrada = format!("{}.{}", partes[0], partes[1]);
        let sig = Signature::from_slice(&B64.decode(partes[2]).unwrap()).unwrap();
        let verificador = VerifyingKey::from(key.public_key());
        verificador.verify(entrada.as_bytes(), &sig).unwrap();
        let claims: Value = serde_json::from_slice(&B64.decode(partes[1]).unwrap()).unwrap();
        assert_eq!(claims["aud"], "https://push.exemplo.net");
        assert_eq!(origin("https://push.exemplo.net:8443/x").unwrap(), "https://push.exemplo.net:8443");
    }
}
