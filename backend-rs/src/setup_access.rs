//! GET /api/setup/access do Python: endereços de acesso local e público da configuração salva.
//! Pendente: só observado até o CI provar. O IP público vem de um serviço externo, com cache de 10 minutos.

use serde_json::{json, Value};
use std::sync::Mutex;
use std::time::{Duration, Instant};

static WAN: Mutex<Option<(Instant, String)>> = Mutex::new(None);
const TTL_WAN: Duration = Duration::from_secs(600);

/// IP público: falha não entra no cache (como no Python).
pub async fn ip_publico() -> String {
    if let Some((quando, ip)) = WAN.lock().unwrap().as_ref() {
        if quando.elapsed() < TTL_WAN {
            return ip.clone();
        }
    }
    let cliente = match reqwest::Client::builder().timeout(Duration::from_millis(2500)).build() {
        Ok(c) => c,
        Err(_) => return String::new(),
    };
    let ip = match cliente.get("https://api.ipify.org").send().await {
        Ok(r) if r.status().is_success() => r.text().await.map(|t| t.trim().to_string()).unwrap_or_default(),
        _ => return String::new(),
    };
    *WAN.lock().unwrap() = Some((Instant::now(), ip.clone()));
    ip
}

pub struct Config<'a> {
    pub dominio: &'a str,
    pub exposicao: &'a str,
    pub tem_token_tunel: bool,
}

/// Monta a resposta. `lan` e `wan` já vêm resolvidos; sem IP público, a nota do Python vale.
pub fn resposta(lan: &str, wan: &str, cfg: &Config) -> Value {
    let mut local = Vec::new();
    if !lan.is_empty() {
        local.push(json!({"name": "Painel", "url": format!("http://{lan}:8000")}));
        if cfg.dominio.is_empty() {
            local.push(json!({"name": "Komodo", "url": format!("http://{lan}:9120")}));
        }
    }
    let mut publico: Vec<Value> = Vec::new();
    let nota: String;
    if !cfg.dominio.is_empty() && (cfg.exposicao == "direct" || cfg.tem_token_tunel) {
        publico = [("Painel", "vertice"), ("Komodo", "komodo"), ("Kopia", "kopia")]
            .iter()
            .map(|(nome, sub)| json!({"name": nome, "url": format!("https://{sub}.{}", cfg.dominio)}))
            .collect();
        nota = if cfg.exposicao == "direct" {
            "O DNS precisa apontar para este servidor, com as portas 80 e 443 liberadas.".into()
        } else {
            "No painel da Cloudflare, aponte estes endereços do túnel para http://verticelab-traefik:80.".into()
        };
    } else if !cfg.dominio.is_empty() {
        nota = "Sem o token do túnel, não há acesso público pelo domínio.".into();
    } else if !wan.is_empty() {
        publico = vec![json!({"name": "Painel", "url": format!("http://{wan}:8000")})];
        nota = "Só abre fora da sua rede se a porta 8000 do roteador chegar a este servidor. É HTTP, sem criptografia: prefira uma VPN.".into();
    } else {
        nota = "Não foi possível descobrir o IP público agora.".into();
    }
    json!({"lan_ip": lan, "wan_ip": wan, "local": local, "public": publico, "public_note": nota})
}
