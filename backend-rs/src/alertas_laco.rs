//! Laço de alertas do Rust, igual a app/main.py::_alert_loop e _check_alerts: a cada 30 s (a primeira rodada após 15 s),
//! lê as fontes, compõe as condições, aplica o estado e envia. Só roda com VERTICELAB_AVALIADOR_ALERTAS=rust.
//! Uma fonte que falha não derruba a rodada: vira o formato de erro que o compoe já trata como "não lido".
#![allow(dead_code)]

use crate::alertas_backup;
use crate::alertas_config;
use crate::alertas_containers;
use crate::alertas_envio;
use crate::alertas_estado::{compoe, Store, Tracker};
use crate::alertas_host;
use crate::alertas_rotas;
use crate::auxiliar_host;
use crate::discos_host;
use bollard::Docker;
use serde_json::{json, Value};
use std::collections::HashMap;
use std::io::{ErrorKind, Write};
use std::path::{Path, PathBuf};
use std::sync::{Mutex, OnceLock};
use std::time::{Duration, SystemTime, UNIX_EPOCH};

pub const INTERVALO: Duration = Duration::from_secs(30);
pub const PRIMEIRA_ESPERA: Duration = Duration::from_secs(15);
const ENDERECO_TELEGRAM: &str = "https://api.telegram.org";
const IDADE_DO_SMART: f64 = 3600.0;

fn agora() -> f64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs_f64()).unwrap_or(0.0)
}

/// Texto do arquivo; ausente vira None (como o FileNotFound do Python), outro erro de leitura é erro.
fn le_texto(caminho: &Path) -> Result<Option<String>, String> {
    match std::fs::read_to_string(caminho) {
        Ok(t) => Ok(Some(t)),
        Err(e) if e.kind() == ErrorKind::NotFound => Ok(None),
        Err(e) => Err(format!("{}: {e}", caminho.display())),
    }
}

/// Volumes mergerfs, iguais a host_disks.install_volumes (fs mergerfs). O primeiro de cada ponto ganha.
pub fn unioes_mergerfs(mountinfo: &str) -> Vec<Value> {
    let mut achados: Vec<(String, Value)> = Vec::new();
    for linha in mountinfo.lines() {
        let Some((esquerda, direita)) = linha.split_once(" - ") else { continue };
        let campos: Vec<&str> = esquerda.split_whitespace().collect();
        let cauda: Vec<&str> = direita.split_whitespace().collect();
        if campos.len() < 5 || cauda.len() < 2 || cauda[0] != "fuse.mergerfs" {
            continue;
        }
        let ponto = discos_host::desescapa(campos[4]);
        if achados.iter().any(|(p, _)| *p == ponto) {
            continue;
        }
        let somente_leitura = cauda.len() > 2 && cauda[2].split(',').next() == Some("ro");
        achados.push((
            ponto.clone(),
            json!({"mount": ponto, "source": cauda[1], "fs": "mergerfs", "disks": [], "read_only": somente_leitura}),
        ));
    }
    achados.sort_by(|a, b| a.0.cmp(&b.0));
    achados.into_iter().map(|(_, v)| v).collect()
}

/// Mensagem de quando o arquivo de backups existe mas não pode ser lido: o mesmo texto de app_backup.alerts().
fn alerta_de_leitura_do_backup() -> Value {
    json!({"key": "backup:", "kind": "backup", "app": "", "text": "Não foi possível ler a agenda de backups"})
}

/// Grava o arquivo de canais de forma atômica e só para o dono, como notify._write.
fn grava_privado(caminho: &Path, texto: &str) -> Result<(), String> {
    use std::os::unix::fs::OpenOptionsExt;
    let tmp = caminho.with_extension("tmp");
    let _ = std::fs::remove_file(&tmp);
    let mut arquivo = std::fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .mode(0o600)
        .open(&tmp)
        .map_err(|e| e.to_string())?;
    arquivo.write_all(texto.as_bytes()).map_err(|e| e.to_string())?;
    drop(arquivo);
    std::fs::rename(&tmp, caminho).map_err(|e| e.to_string())
}

/// Estado que as rotas leem: o Tracker e as condições da última leitura (ALERTS_NOW do Python).
/// Só existe com o laço do Rust ligado; com o Python avaliando, GET /api/alerts e POST /api/alerts/delete vão ao Python.
pub struct Compartilhado {
    pub tracker: Tracker,
    pub agora: Vec<Value>,
}

static ESTADO: OnceLock<Mutex<Compartilhado>> = OnceLock::new();

pub fn estado() -> Option<&'static Mutex<Compartilhado>> {
    ESTADO.get()
}

/// Trava o estado mesmo se uma rodada anterior entrou em pânico com ele travado.
pub fn trava(m: &Mutex<Compartilhado>) -> std::sync::MutexGuard<'_, Compartilhado> {
    m.lock().unwrap_or_else(|e| e.into_inner())
}

/// Condições de agora no formato de ALERTS_NOW: since vem do Tracker (ou agora, se ainda não tem).
pub fn visao_agora(tracker: &Tracker, achados: &[crate::alertas_estado::Cond], agora: f64) -> Vec<Value> {
    achados
        .iter()
        .map(|c| {
            let desde = tracker.since(&c.key).unwrap_or(agora);
            json!({"key": c.key, "kind": c.kind, "app": c.app, "text": c.text, "since": crate::rotas_host::iso(desde as i64)})
        })
        .collect()
}

/// Tira as inscrições que o navegador cancelou (404/410), como notify._send_push.
pub fn apaga_inscricoes(caminho: &Path, mortas: &[String]) -> Result<(), String> {
    let texto = std::fs::read_to_string(caminho).map_err(|e| e.to_string())?;
    let mut cfg: Value = serde_json::from_str(&texto).map_err(|_| "notifications.json ilegível".to_string())?;
    if let Some(subs) = cfg["push"]["subscriptions"].as_array_mut() {
        subs.retain(|s| !mortas.iter().any(|m| Some(m.as_str()) == s["endpoint"].as_str()));
    }
    grava_privado(caminho, &serde_json::to_string_pretty(&cfg).map_err(|e| e.to_string())?)
}

pub struct Laco {
    docker: Docker,
    cliente: reqwest::Client,
    dados: PathBuf,
    host_proc: PathBuf,
    sys: PathBuf,
    traefik_url: String,
    dominio: String,
    estado: &'static Mutex<Compartilhado>,
    smart_lido_em: f64,
    smart: Vec<Value>,
    smart_checado: f64,
    falhas_de_canal: HashMap<String, String>,
}

impl Laco {
    async fn smart_agora(&mut self, agora: f64) {
        if self.smart_lido_em == 0.0 || agora - self.smart_lido_em > IDADE_DO_SMART {
            let mut lidos = Vec::new();
            for disco in discos_host::physical_disks(&self.sys) {
                lidos.push(auxiliar_host::le_disco_smart(&self.docker, &disco).await);
            }
            self.smart = lidos;
            self.smart_lido_em = agora;
        }
    }

    /// Uma rodada, igual a _check_alerts. Erro só para a configuração ou o histórico; as fontes isolam o próprio erro.
    pub async fn ciclo(&mut self, agora: f64) -> Result<(), String> {
        let ajustes_texto = le_texto(&self.dados.join("alerts.json"))?;
        let configuracao = alertas_config::ajustes(ajustes_texto.as_deref());
        let canais_texto = le_texto(&self.dados.join("notifications.json"))?;
        let canais = alertas_config::canais(canais_texto.as_deref())?;
        // Backups: arquivo ausente não é erro; arquivo que não se lê ou não é JSON vira o alerta de leitura.
        let (alertas_backup_lista, job) = match le_texto(&self.dados.join("app-backups.json")) {
            Err(_) => (vec![alerta_de_leitura_do_backup()], None),
            Ok(None) => (Vec::new(), None),
            Ok(Some(texto)) => match serde_json::from_str::<Value>(&texto) {
                Ok(estado) => (alertas_backup::alertas(Some(&texto)), estado.get("job").cloned()),
                Err(_) => (vec![alerta_de_leitura_do_backup()], None),
            },
        };

        // Métricas e armazenamento: uma leitura de cada, com o erro guardado no próprio formato.
        let mountinfo = std::fs::read_to_string(self.host_proc.join("1/mountinfo")).unwrap_or_default();
        let meminfo = std::fs::read_to_string(self.host_proc.join("meminfo")).unwrap_or_default();
        let volumes_do_host = discos_host::host_volumes(&mountinfo, &self.sys);
        let unioes = unioes_mergerfs(&mountinfo);
        let discos = discos_host::physical_disks(&self.sys);
        let montagens: Vec<String> = volumes_do_host.iter().filter_map(|v| v["mount"].as_str().map(String::from)).collect();
        let (uso, erro_uso) = match auxiliar_host::le_uso(&self.docker, &montagens).await {
            Ok(v) => (v, String::new()),
            Err(e) => (json!({}), e),
        };
        let armazenamento = alertas_host::montar(&uso, &volumes_do_host, &unioes, &discos, &erro_uso, false);
        let mut metricas = alertas_host::metrics(&meminfo, &self.sys);
        metricas["sampled_at"] = json!(agora.round() as i64);
        metricas["disks_loading"] = json!(false);
        metricas["disks_error"] = armazenamento["error"].clone();
        let volumes = alertas_host::gravaveis(armazenamento["disks"].as_array().map(|a| a.as_slice()).unwrap_or(&[]));

        let containers = match alertas_containers::coleta(&self.docker).await {
            Ok(lista) => json!({"containers": lista}),
            Err(e) => json!({"containers": [], "error": e}),
        };
        let pausados = alertas_backup::pausados(job.as_ref());
        let rotas = alertas_rotas::monta(&self.cliente, &self.traefik_url, &self.dominio).await;

        self.smart_agora(agora).await;
        let fresh = !self.smart.is_empty() && self.smart_lido_em != self.smart_checado;

        let entrada = json!({
            "metricas": metricas,
            "volumes": volumes,
            "containers": containers,
            "pausados": pausados,
            "rotas": rotas,
            "smart": self.smart,
            "configuracao": configuracao,
        });
        // Trava só a parte sem espera: compor, avançar o estado e guardar a visão de agora.
        let enviar = {
            let mut estado = trava(self.estado);
            let (achados, nao_lidos, salvou) = compoe(estado.tracker.store(), &entrada, &alertas_backup_lista, agora, fresh)
                .map_err(|e| e.to_string())?;
            if fresh && salvou {
                self.smart_checado = self.smart_lido_em;
            }
            let enviar = estado.tracker.step(&achados, &configuracao, agora, &nao_lidos);
            estado.agora = visao_agora(&estado.tracker, &achados, agora);
            enviar
        };
        if enviar.is_empty() {
            return Ok(());
        }
        let host = self.docker.info().await.ok().and_then(|i| i.name).unwrap_or_default();
        let linhas: Vec<&str> = enviar.iter().map(|c| c.text.as_str()).collect();
        let texto = if linhas.len() == 1 {
            format!("{host}: {}", linhas[0])
        } else {
            format!("{host}: {} alertas\n{}", linhas.len(), linhas.iter().map(|l| format!("• {l}")).collect::<Vec<_>>().join("\n"))
        };
        let despacho = alertas_envio::despacha(&self.cliente, ENDERECO_TELEGRAM, &canais, &texto, agora as u64).await;
        for (canal, motivo) in &despacho.falhas {
            if self.falhas_de_canal.get(canal) != Some(motivo) {
                self.falhas_de_canal.insert(canal.clone(), motivo.clone());
                println!("[alertas] falha no canal {canal}: {motivo}");
            }
        }
        if !despacho.mortas.is_empty() {
            let _trava = crate::alertas_api::trava_canais();
            if let Err(e) = apaga_inscricoes(&self.dados.join("notifications.json"), &despacho.mortas) {
                println!("[alertas] não foi possível tirar inscrições canceladas: {e}");
            }
        }
        if despacho.ok {
            trava(self.estado).tracker.mark_sent(&enviar, agora);
        }
        Ok(())
    }
}

/// Liga o laço em segundo plano. Chamado só quando a chave está em rust.
pub async fn inicia(dados: PathBuf, host_proc: PathBuf, sys: PathBuf, traefik_url: String, dominio: String) -> Result<(), String> {
    let docker = Docker::connect_with_defaults().map_err(|e| e.to_string())?;
    let store = Store::open(&dados.join("history.db")).map_err(|e| e.to_string())?;
    let compartilhado = Mutex::new(Compartilhado { tracker: Tracker::new(store, agora()), agora: Vec::new() });
    if ESTADO.set(compartilhado).is_err() {
        return Err("laço de alertas já iniciado".into());
    }
    let mut laco = Laco {
        docker,
        cliente: reqwest::Client::new(),
        dados,
        host_proc,
        sys,
        traefik_url,
        dominio,
        estado: ESTADO.get().expect("estado recém-criado"),
        smart_lido_em: 0.0,
        smart: Vec::new(),
        smart_checado: 0.0,
        falhas_de_canal: HashMap::new(),
    };
    tokio::spawn(async move {
        tokio::time::sleep(PRIMEIRA_ESPERA).await;
        loop {
            if let Err(e) = laco.ciclo(agora()).await {
                println!("[alertas] ciclo falhou: {e}");
            }
            tokio::time::sleep(INTERVALO).await;
        }
    });
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn unioes_mergerfs_como_o_python() {
        let mountinfo = "35 1 0:33 / /dados rw,relatime - fuse.mergerfs /disco1:/disco2 rw,allow_other\n\
                         36 1 0:34 / /midia\\040teste rw - fuse.mergerfs /disco3 ro,allow_other\n\
                         37 1 8:1 / / rw - ext4 /dev/sda1 rw\n";
        let unioes = unioes_mergerfs(mountinfo);
        assert_eq!(unioes.len(), 2);
        assert_eq!(unioes[0]["mount"], "/dados");
        assert_eq!(unioes[0]["source"], "/disco1:/disco2");
        assert_eq!(unioes[0]["read_only"], false);
        assert_eq!(unioes[1]["mount"], "/midia teste");
        assert_eq!(unioes[1]["read_only"], true);
    }

    #[test]
    fn inscricao_cancelada_sai_e_o_arquivo_fica_privado() {
        let dir = std::env::temp_dir().join(format!("vl-laco-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let caminho = dir.join("notifications.json");
        std::fs::write(
            &caminho,
            r#"{"push": {"subscriptions": [{"endpoint": "https://a.teste/morta"}, {"endpoint": "https://a.teste/ok"}]}}"#,
        )
        .unwrap();
        apaga_inscricoes(&caminho, &["https://a.teste/morta".to_string()]).unwrap();
        let cfg: Value = serde_json::from_str(&std::fs::read_to_string(&caminho).unwrap()).unwrap();
        let subs = cfg["push"]["subscriptions"].as_array().unwrap();
        assert_eq!(subs.len(), 1);
        assert_eq!(subs[0]["endpoint"], "https://a.teste/ok");
        use std::os::unix::fs::PermissionsExt;
        let modo = std::fs::metadata(&caminho).unwrap().permissions().mode() & 0o777;
        assert_eq!(modo, 0o600);
        let _ = std::fs::remove_dir_all(&dir);
    }
}
