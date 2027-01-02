//! Configuração do container auxiliar de vida curta, igual a app/host_helper.py::run.
//! Só monta a configuração (sem Docker): o fixture tests/fixtures/auxiliar_host_casos.json, gerado
//! pelo Python com o Docker simulado, prova que as duas pontas pedem o mesmo container.

use bollard::{
    container::{AttachContainerOptions, Config, CreateContainerOptions, LogOutput, LogsOptions, RemoveContainerOptions, WaitContainerOptions},
    errors::Error as DockerError,
    models::{DeviceMapping, HostConfig},
    Docker,
};
use futures_util::StreamExt;
use tokio::io::AsyncWriteExt;
use serde_json::{json, Value};
use std::{collections::HashMap, sync::OnceLock, time::Duration};

pub const LABEL: &str = "verticelab.helper";
/// Container do painel de onde vem a imagem do auxiliar (igual a host_helper.UI_CONTAINER).
pub const UI_CONTAINER: &str = "verticelab-ui";

/// Identifica os auxiliares deste processo, como host_helper.OWNER.
pub(crate) fn dono_do_processo() -> &'static str {
    static DONO: OnceLock<String> = OnceLock::new();
    DONO.get_or_init(|| format!("{:032x}", rand::random::<u128>()))
}

#[derive(Debug)]
pub struct Saida {
    pub codigo: i64,
    pub stdout: String,
    pub stderr: String,
}

fn texto_lista(v: &Value) -> Option<Vec<String>> {
    v.as_array().map(|a| a.iter().filter_map(|x| x.as_str().map(String::from)).collect())
}

/// Converte a configuração de configura_uso/configura_smartctl no que o bollard recebe. Mesmas travas do Python.
fn monta_config(imagem: &str, cfg: &Value) -> Config<String> {
    let binds: Vec<String> = cfg["volumes"]
        .as_object()
        .map(|o| {
            o.iter()
                .map(|(origem, alvo)| {
                    format!("{origem}:{}:{}", alvo["bind"].as_str().unwrap_or(""), alvo["mode"].as_str().unwrap_or("ro"))
                })
                .collect()
        })
        .unwrap_or_default();
    let devices: Vec<DeviceMapping> = cfg["devices"]
        .as_array()
        .map(|a| {
            a.iter()
                .filter_map(|d| d.as_str())
                .filter_map(|d| {
                    let mut partes = d.split(':');
                    Some(DeviceMapping {
                        path_on_host: Some(partes.next()?.to_string()),
                        path_in_container: Some(partes.next()?.to_string()),
                        cgroup_permissions: Some(partes.next()?.to_string()),
                    })
                })
                .collect()
        })
        .unwrap_or_default();
    let hospedagem = HostConfig {
        network_mode: cfg["network_mode"].as_str().map(String::from),
        readonly_rootfs: cfg["read_only"].as_bool(),
        security_opt: texto_lista(&cfg["security_opt"]),
        cap_drop: texto_lista(&cfg["cap_drop"]),
        cap_add: texto_lista(&cfg["cap_add"]),
        devices: Some(devices),
        binds: Some(binds),
        privileged: Some(cfg["privileged"].as_bool().unwrap_or(false)),
        pid_mode: cfg["pid_mode"].as_str().map(String::from),
        ..Default::default()
    };
    let mut labels = HashMap::new();
    labels.insert(LABEL.to_string(), dono_do_processo().to_string());
    Config {
        image: Some(imagem.to_string()),
        entrypoint: texto_lista(&cfg["entrypoint"]),
        cmd: texto_lista(&cfg["command"]),
        user: cfg["user"].as_str().map(String::from),
        labels: Some(labels),
        host_config: Some(hospedagem),
        ..Default::default()
    }
}

/// Imagem do próprio painel: o auxiliar usa a mesma versão do código em execução.
pub async fn imagem_do_painel(docker: &Docker) -> Result<String, String> {
    docker
        .inspect_container(UI_CONTAINER, None)
        .await
        .map_err(|e| format!("painel sem container: {e}"))?
        .image
        .ok_or_else(|| "painel sem imagem".to_string())
}

async fn registro(docker: &Docker, nome: &str, stdout: bool) -> String {
    let mut fluxo = docker.logs(
        nome,
        Some(LogsOptions::<String> { stdout, stderr: !stdout, follow: false, ..Default::default() }),
    );
    let mut bytes = Vec::new();
    while let Some(Ok(linha)) = fluxo.next().await {
        match linha {
            LogOutput::StdOut { message } if stdout => bytes.extend_from_slice(&message),
            LogOutput::StdErr { message } if !stdout => bytes.extend_from_slice(&message),
            _ => {}
        }
    }
    String::from_utf8_lossy(&bytes).into_owned()
}

pub(crate) async fn executa(docker: &Docker, nome: &str, limite: Duration) -> Result<Saida, String> {
    docker.start_container::<String>(nome, None).await.map_err(|e| format!("auxiliar não iniciou: {e}"))?;
    let mut espera = docker.wait_container(nome, None::<WaitContainerOptions<String>>);
    let codigo = match tokio::time::timeout(limite, espera.next()).await {
        Err(_) => return Err(format!("não terminou em {} s", limite.as_secs())),
        Ok(None) => return Err("sem resposta do auxiliar".to_string()),
        Ok(Some(Ok(r))) => r.status_code,
        // Código diferente de zero chega como erro no bollard; o Python devolve o código sem levantar exceção.
        Ok(Some(Err(DockerError::DockerContainerWaitError { code, .. }))) => code,
        Ok(Some(Err(e))) => return Err(e.to_string()),
    };
    Ok(Saida {
        codigo,
        stdout: registro(docker, nome, true).await,
        stderr: registro(docker, nome, false).await,
    })
}

/// Como roda, mas o texto vai pela entrada padrão do container (sem variável de ambiente nem arquivo).
/// Sem rede, sem montagem e sem privilégios, como nas outras rodadas do auxiliar.
pub async fn roda_com_entrada(docker: &Docker, imagem: &str, cfg: &Value, entrada: &str, limite: Duration) -> Result<Saida, String> {
    let nome = format!("verticelab-aux-{:016x}", rand::random::<u64>());
    let mut config = monta_config(imagem, cfg);
    config.open_stdin = Some(true);
    config.attach_stdin = Some(true);
    config.stdin_once = Some(true);
    docker
        .create_container(Some(CreateContainerOptions { name: nome.clone(), platform: None }), config)
        .await
        .map_err(|e| format!("auxiliar não criou: {e}"))?;
    let resultado = async {
        // Anexa antes de iniciar, como o Python: iniciar antes fecha a entrada
        // padrão e o comando lê um arquivo vazio, conforme o tempo do Docker.
        let mut anexo = docker
            .attach_container::<String>(
                &nome,
                Some(AttachContainerOptions { stdin: Some(true), stream: Some(true), stdout: Some(true), stderr: Some(true), logs: Some(false), detach_keys: None }),
            )
            .await
            .map_err(|e| format!("auxiliar não recebeu a entrada: {e}"))?;
        docker.start_container::<String>(&nome, None).await.map_err(|e| format!("auxiliar não iniciou: {e}"))?;
        anexo.input.write_all(entrada.as_bytes()).await.map_err(|e| e.to_string())?;
        anexo.input.shutdown().await.map_err(|e| e.to_string())?;
        // A conexão fica aberta até o comando terminar, como o socket do Python:
        // fechar logo depois de escrever faz o Docker descartar a entrada que o
        // processo ainda não leu, e o comando enxerga um arquivo vazio às vezes.
        let dreno = tokio::spawn(async move {
            let mut saida = anexo.output;
            while saida.next().await.is_some() {}
        });
        let mut espera = docker.wait_container(&nome, None::<WaitContainerOptions<String>>);
        let codigo = match tokio::time::timeout(limite, espera.next()).await {
            Err(_) => return Err(format!("não terminou em {} s", limite.as_secs())),
            Ok(None) => return Err("sem resposta do auxiliar".to_string()),
            Ok(Some(Ok(r))) => r.status_code,
            Ok(Some(Err(DockerError::DockerContainerWaitError { code, .. }))) => code,
            Ok(Some(Err(e))) => return Err(e.to_string()),
        };
        dreno.abort();
        Ok(Saida { codigo, stdout: registro(docker, &nome, true).await, stderr: registro(docker, &nome, false).await })
    }
    .await;
    let _ = docker
        .remove_container(&nome, Some(RemoveContainerOptions { force: true, v: true, link: false }))
        .await;
    resultado
}

/// Roda a configuração num container de vida curta e o remove em todo caminho, inclusive em erro ou prazo.
/// Levanta erro se o container não subir ou não terminar no prazo.
pub async fn roda(docker: &Docker, imagem: &str, cfg: &Value, limite: Duration) -> Result<Saida, String> {
    let nome = format!("verticelab-aux-{:016x}", rand::random::<u64>());
    docker
        .create_container(
            Some(CreateContainerOptions { name: nome.clone(), platform: None }),
            monta_config(imagem, cfg),
        )
        .await
        .map_err(|e| format!("auxiliar não criou: {e}"))?;
    let resultado = executa(docker, &nome, limite).await;
    let _ = docker
        .remove_container(&nome, Some(RemoveContainerOptions { force: true, v: true, link: false }))
        .await;
    resultado
}



/// Mesmo texto de app/host_disks.py::USAGE_SCRIPT. Uma linha de JSON: caminho -> [total, usado, disponível].
pub const USAGE_SCRIPT: &str = r#"
import json, os, sys
out = {}
for path in sys.argv[1:]:
    try:
        s = os.statvfs("/host" + path)
    except OSError:
        continue
    out[path] = [s.f_blocks * s.f_frsize, (s.f_blocks - s.f_bfree) * s.f_frsize, s.f_bavail * s.f_frsize]
print(json.dumps(out))
"#;

/// Configuração do container da leitura de uso: `python -I -c` com os caminhos, DAC_READ_SEARCH e `/` em `/host` só leitura.
pub fn configura_uso(montagens: &[String]) -> Value {
    let mut comando = vec!["-I".to_string(), "-c".to_string(), USAGE_SCRIPT.to_string()];
    comando.extend(montagens.iter().cloned());
    json!({
        "entrypoint": ["python"],
        "command": comando,
        "labels": {LABEL: "<dono>"},
        "network_mode": "none",
        "environment": {},
        "mounts": [],
        "tmpfs": {},
        "read_only": true,
        "security_opt": ["no-new-privileges"],
        "cap_drop": ["ALL"],
        "cap_add": ["DAC_READ_SEARCH"],
        "devices": [],
        "volumes": {"/": {"bind": "/host", "mode": "ro"}},
        "pid_mode": null,
        "privileged": false,
    })
}

/// Mesmo ENTER_HOST de app/host_admin.py: entra nos namespaces do PID 1 do host e roda `sh -c <script> sh <args>`.
/// Igual a host_helper.run com pid_mode host, privileged e sem capacidades cortadas.
pub fn configura_host(script: &str, args: &[String]) -> Value {
    let mut comando = vec![
        "-t".to_string(), "1".to_string(), "-m".to_string(), "-u".to_string(), "-i".to_string(),
        "-n".to_string(), "--".to_string(), "sh".to_string(), "-c".to_string(), script.to_string(), "sh".to_string(),
    ];
    comando.extend(args.iter().cloned());
    json!({
        "entrypoint": ["nsenter"],
        "command": comando,
        "labels": {LABEL: "<dono>"},
        "network_mode": "none",
        "environment": {},
        "mounts": [],
        "tmpfs": {},
        "read_only": true,
        "security_opt": ["no-new-privileges"],
        "cap_drop": [],
        "cap_add": [],
        "devices": [],
        "volumes": {},
        "pid_mode": "host",
        "privileged": true,
    })
}

/// Configuração de um smartctl sobre `/dev/<disco>`: SYS_ADMIN no NVMe, SYS_RAWIO nos demais, disco aberto para escrita.
pub fn configura_smartctl(disco: &str, nvme: bool, args: &[&str]) -> Value {
    let caminho = format!("/dev/{disco}");
    let cap = if nvme { "SYS_ADMIN" } else { "SYS_RAWIO" };
    let mut comando = vec!["-j".to_string()];
    comando.extend(args.iter().map(|a| a.to_string()));
    comando.push(caminho.clone());
    json!({
        "entrypoint": ["smartctl"],
        "command": comando,
        "labels": {LABEL: "<dono>"},
        "network_mode": "none",
        "environment": {},
        "mounts": [],
        "tmpfs": {},
        "read_only": true,
        "security_opt": ["no-new-privileges"],
        "cap_drop": ["ALL"],
        "cap_add": [cap],
        "devices": [format!("{caminho}:{caminho}:rw")],
        "volumes": {},
        "pid_mode": null,
        "privileged": false,
    })
}

/// Uso dos volumes pelo auxiliar, igual a host_disks._read_usage: {caminho: [total, usado, disponível]} em bytes.
/// Sem volumes, nada a medir. Código diferente de zero vira erro com o fim do stderr, como no Python.
pub async fn le_uso(docker: &Docker, montagens: &[String]) -> Result<Value, String> {
    if montagens.is_empty() {
        return Ok(json!({}));
    }
    let imagem = imagem_do_painel(docker).await?;
    let saida = roda(docker, &imagem, &configura_uso(montagens), Duration::from_secs(45)).await?;
    if saida.codigo != 0 {
        let fim: String = saida.stderr.trim().chars().rev().take(200).collect::<Vec<_>>().into_iter().rev().collect();
        return Err(fim);
    }
    serde_json::from_str(&saida.stdout).map_err(|e| format!("uso ilegível: {e}"))
}

async fn smartctl_uma_vez(docker: &Docker, imagem: &str, disco: &str, nvme: bool, args: &[&str]) -> Result<(i64, Value), String> {
    let saida = roda(docker, imagem, &configura_smartctl(disco, nvme, args), Duration::from_secs(45)).await?;
    let dados = if saida.stdout.is_empty() {
        json!({})
    } else {
        serde_json::from_str(&saida.stdout).map_err(|e| format!("smartctl ilegível: {e}"))?
    };
    Ok((saida.codigo, dados))
}

/// Igual a host_disks._smartctl: roda o smartctl no auxiliar e, se a ponte USB pedir, tenta de novo com `-d sat`.
pub async fn le_smart(docker: &Docker, disco: &str, nvme: bool, args: &[&str]) -> Result<(i64, Value), String> {
    let imagem = imagem_do_painel(docker).await?;
    let (codigo, dados) = smartctl_uma_vez(docker, &imagem, disco, nvme, args).await?;
    let mensagens: Vec<&str> = dados["smartctl"]["messages"]
        .as_array()
        .map(|ms| ms.iter().filter_map(|m| m["string"].as_str()).collect())
        .unwrap_or_default();
    if mensagens.join(" ").contains("USB bridge") {
        let mut com_sat = args.to_vec();
        com_sat.extend(["-d", "sat"]);
        return smartctl_uma_vez(docker, &imagem, disco, nvme, &com_sat).await;
    }
    Ok((codigo, dados))
}

/// Igual a host_disks._read_disk_smart: estado SMART de um disco de discos_host::physical_disks.
pub async fn le_disco_smart(docker: &Docker, disco: &Value) -> Value {
    let nome = disco["device"].as_str().unwrap_or_default();
    let tipo = disco["type"].as_str().unwrap_or_default();
    let modelo = disco["model"].as_str().unwrap_or_default();
    let base = json!({
        "device": format!("/dev/{nome}"),
        "name": nome,
        "model": if modelo.is_empty() { tipo } else { modelo },
    });
    if tipo == "Disco virtual" || tipo == "Cartão SD ou eMMC" {
        return json!({"device": base["device"], "name": nome, "model": base["model"], "state": "unsupported"});
    }
    // Disco em repouso não é acordado só para a leitura.
    let mut smart = match le_smart(docker, nome, tipo == "NVMe", &["-a", "-n", "standby,3"]).await {
        Ok((codigo, dados)) => crate::alertas_host::parse_smart(codigo, &dados),
        Err(_) => json!({"state": "error"}),
    };
    if smart["state"] == "error" {
        smart["error"] = json!("Leitura SMART falhou.");
    }
    let mut saida = base.as_object().cloned().unwrap_or_default();
    for (chave, valor) in smart.as_object().cloned().unwrap_or_default() {
        saida.insert(chave, valor);
    }
    let modelo_final = smart["model"].as_str().filter(|m| !m.is_empty()).map(|m| json!(m)).unwrap_or_else(|| base["model"].clone());
    saida.insert("model".into(), modelo_final);
    Value::Object(saida)
}

#[cfg(test)]
mod docker_tests {
    //! Precisam de um daemon Docker e de alpine:3.20 já baixada. Rodam no job de CI com `--ignored`.
    use super::*;

    fn cfg_sh(comando: &str) -> Value {
        json!({
            "entrypoint": ["sh"],
            "command": ["-c", comando],
            "network_mode": "none",
            "read_only": true,
            "security_opt": ["no-new-privileges"],
            "cap_drop": ["ALL"],
            "cap_add": [],
            "devices": [],
            "volumes": {},
        })
    }

    async fn sem_containers_do_auxiliar(docker: &Docker) -> bool {
        use bollard::container::ListContainersOptions;
        let mut filtros = HashMap::new();
        filtros.insert("label".to_string(), vec![format!("{LABEL}={}", dono_do_processo())]);
        let lista = docker
            .list_containers(Some(ListContainersOptions::<String> { all: true, filters: filtros, ..Default::default() }))
            .await
            .unwrap();
        lista.is_empty()
    }

    fn imagem() -> String {
        std::env::var("VERTICELAB_AUX_IMAGE").unwrap_or_else(|_| "alpine:3.20".to_string())
    }

    #[tokio::test]
    #[ignore]
    async fn roda_devolve_codigo_e_saidas() {
        let docker = Docker::connect_with_defaults().unwrap();
        let saida = roda(&docker, &imagem(), &cfg_sh("echo ola; echo erro >&2"), Duration::from_secs(30)).await.unwrap();
        assert_eq!(saida.codigo, 0);
        assert_eq!(saida.stdout, "ola\n");
        assert_eq!(saida.stderr, "erro\n");
        assert!(sem_containers_do_auxiliar(&docker).await);
    }

    #[tokio::test]
    #[ignore]
    async fn codigo_diferente_de_zero_nao_e_erro() {
        let docker = Docker::connect_with_defaults().unwrap();
        let saida = roda(&docker, &imagem(), &cfg_sh("exit 3"), Duration::from_secs(30)).await.unwrap();
        assert_eq!(saida.codigo, 3);
        assert!(sem_containers_do_auxiliar(&docker).await);
    }

    #[tokio::test]
    #[ignore]
    async fn prazo_estourado_erro_e_container_removido() {
        let docker = Docker::connect_with_defaults().unwrap();
        let resultado = roda(&docker, &imagem(), &cfg_sh("sleep 60"), Duration::from_secs(2)).await;
        assert!(resultado.unwrap_err().contains("não terminou"));
        assert!(sem_containers_do_auxiliar(&docker).await);
    }

    /// Roda o uso de verdade no daemon. Precisa de um container `verticelab-ui` com python (no CI, python:3.12-alpine).
    /// Escreve os totais em COMPARA_USO para o job comparar com host_disks._read_usage.
    #[tokio::test]
    #[ignore]
    async fn uso_dos_volumes_ao_vivo() {
        let docker = Docker::connect_with_defaults().unwrap();
        let proc_ = std::env::var("HOST_PROC").unwrap_or_else(|_| "/proc".to_string());
        let mountinfo = std::fs::read_to_string(std::path::Path::new(&proc_).join("1/mountinfo")).unwrap();
        let volumes = crate::discos_host::host_volumes(&mountinfo, std::path::Path::new("/sys"));
        let montagens: Vec<String> = volumes.iter().filter_map(|v| v["mount"].as_str().map(String::from)).collect();
        let uso = le_uso(&docker, &montagens).await.unwrap();
        let totais: serde_json::Map<String, Value> = uso
            .as_object()
            .unwrap()
            .iter()
            .map(|(k, v)| (k.clone(), v[0].clone()))
            .collect();
        if let Ok(caminho) = std::env::var("COMPARA_USO") {
            std::fs::write(caminho, Value::Object(totais).to_string()).unwrap();
        }
    }

    /// Roda o SMART de verdade pelo auxiliar nos discos do host e num disco que não existe (caminho de erro).
    /// Escreve {nome: estado} em COMPARA_SMART para o job comparar com host_disks._read_disk_smart.
    #[tokio::test]
    #[ignore]
    async fn smart_dos_discos_ao_vivo() {
        let docker = Docker::connect_with_defaults().unwrap();
        let mut estados = serde_json::Map::new();
        for disco in crate::discos_host::physical_disks(std::path::Path::new("/sys")) {
            let lido = le_disco_smart(&docker, &disco).await;
            estados.insert(disco["device"].as_str().unwrap().to_string(), lido["state"].clone());
        }
        let ausente = json!({"device": "sdzz", "type": "HD", "model": ""});
        let lido = le_disco_smart(&docker, &ausente).await;
        estados.insert("fake:sdzz".to_string(), lido["state"].clone());
        if let Ok(caminho) = std::env::var("COMPARA_SMART") {
            std::fs::write(caminho, Value::Object(estados).to_string()).unwrap();
        }
    }

    #[test]
    fn monta_config_com_as_travas_do_python() {
        let cfg = configura_uso(&["/".to_string()]);
        let config = monta_config("img", &cfg);
        let hc = config.host_config.unwrap();
        assert_eq!(hc.network_mode.as_deref(), Some("none"));
        assert_eq!(hc.readonly_rootfs, Some(true));
        assert_eq!(hc.cap_add, Some(vec!["DAC_READ_SEARCH".to_string()]));
        assert_eq!(hc.binds, Some(vec!["/:/host:ro".to_string()]));
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn configuracao_bate_com_o_auxiliar_do_python() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/auxiliar_host_casos.json")).unwrap();
        for caso in casos {
            let got: Value = match caso["chamada"].as_str().unwrap() {
                "usage" => configura_uso(&["/".to_string(), "/dados".to_string()]),
                _ => {
                    let nome = caso["nome"].as_str().unwrap();
                    if nome.contains("NVMe") {
                        configura_smartctl("nvme0n1", true, &["-a"])
                    } else {
                        configura_smartctl("sda", false, &["-a", "-n", "standby,3"])
                    }
                }
            };
            let esperado = &caso["criacao"];
            // O fixture traz também a imagem, que vem do container do painel: fora desta comparação.
            for chave in ["entrypoint", "command", "labels", "network_mode", "environment", "mounts", "tmpfs", "read_only",
                          "security_opt", "cap_drop", "cap_add", "devices", "volumes", "pid_mode", "privileged"] {
                assert_eq!(got.get(chave), esperado.get(chave), "{}: {chave}", caso["nome"]);
            }
        }
    }
}

/// Troca de leitura com o `files_agent.py` (igual a app/host_helper.py::exchange, sem o upload).
/// O pedido é uma linha JSON na entrada; a saída é uma linha JSON de cabeçalho e, depois, o corpo.
pub const LIMITE_STDERR: usize = 4000;

/// Bytes que vão para a entrada do auxiliar: a linha JSON do pedido, com quebra de linha.
pub fn pedido_linha(pedido: &Value) -> Vec<u8> {
    let mut bytes = pedido.to_string().into_bytes();
    bytes.push(b'\n');
    bytes
}

/// Separa a saída: a primeira linha é o cabeçalho JSON, o resto é o corpo. Sem quebra de linha, não houve resposta.
pub fn separa_resposta(saida: &[u8]) -> Result<(Value, Vec<u8>), String> {
    let Some(fim) = saida.iter().position(|b| *b == b'\n') else {
        return Err("sem resposta".to_string());
    };
    let cabecalho: Value = serde_json::from_slice(&saida[..fim]).map_err(|e| format!("resposta inválida: {e}"))?;
    Ok((cabecalho, saida[fim + 1..].to_vec()))
}

/// Configuração de leitura: sem rede, sistema de arquivos só de leitura, sem privilégios, só
/// DAC_READ_SEARCH, e a pasta de primeiro nível montada em /files só para leitura.
pub fn configura_leitura(montagem: &str) -> Value {
    json!({
        "command": ["python", "-I", "/app/files_agent.py"],
        "network_mode": "none",
        "read_only": true,
        "security_opt": ["no-new-privileges"],
        "cap_drop": ["ALL"],
        "cap_add": ["DAC_READ_SEARCH"],
        "devices": [],
        "volumes": { montagem: { "bind": "/files", "mode": "ro" } },
    })
}

/// Capacidades de escrita do auxiliar, as mesmas que o Python pede em `files_host._open`.
const CAPACIDADES_DE_ESCRITA: [&str; 3] = ["DAC_OVERRIDE", "CHOWN", "FOWNER"];

/// Configuração do auxiliar para escrita: montagem rw da pasta de primeiro nível, como `_open` do Python.
///
/// Só aceita uma pasta de primeiro nível (ex.: `/srv`): nunca `/`, nunca caminho relativo nem com
/// `..`. O agente confere cada parte do caminho, então um link no meio dele não desvia a montagem.
/// Rede desligada, rootfs só leitura, sem capacidades além das de escrita listadas acima.
pub fn configura_escrita(montagem: &str) -> Result<Value, String> {
    let nome = montagem.strip_prefix('/').unwrap_or("");
    if nome.is_empty() || nome.contains('/') || nome == "." || nome == ".." {
        return Err("escrita só monta pasta de primeiro nível".into());
    }
    Ok(json!({
        "command": ["python", "-I", "/app/files_agent.py"],
        "network_mode": "none",
        "read_only": true,
        "security_opt": ["no-new-privileges"],
        "cap_drop": ["ALL"],
        "cap_add": CAPACIDADES_DE_ESCRITA,
        "devices": [],
        "volumes": { montagem: { "bind": "/files", "mode": "rw" } },
    }))
}

/// Troca de escrita: pedido e conteúdo entram pela entrada, a resposta sai pela saída. Só monta
/// pasta de primeiro nível (a conferência fica em `configura_escrita`). Remove o container em todo caminho.
pub async fn troca_escrita(
    docker: &Docker,
    imagem: &str,
    montagem: &str,
    pedido: &Value,
    corpo: &[u8],
    limite: Duration,
) -> Result<(Value, Vec<u8>), String> {
    use bollard::container::AttachContainerOptions;

    let cfg = configura_escrita(montagem)?;
    let nome = format!("verticelab-aux-{:016x}", rand::random::<u64>());
    let mut config = monta_config(imagem, &cfg);
    config.open_stdin = Some(true);
    config.attach_stdin = Some(true);
    config.attach_stdout = Some(true);
    config.attach_stderr = Some(true);
    config.tty = Some(false);
    docker
        .create_container(Some(CreateContainerOptions { name: nome.clone(), platform: None }), config)
        .await
        .map_err(|e| format!("auxiliar não criou: {e}"))?;
    let mut entrada = pedido_linha(pedido);
    entrada.extend_from_slice(corpo);
    let resultado = troca_com_container_bytes(docker, &nome, entrada, limite, AttachContainerOptions::<String> {
        stdin: Some(true),
        stdout: Some(true),
        stderr: Some(true),
        stream: Some(true),
        logs: None,
        ..Default::default()
    })
    .await;
    let _ = docker.remove_container(&nome, Some(RemoveContainerOptions { force: true, ..Default::default() })).await;
    resultado
}

/// Roda uma troca de leitura: envia o pedido pela entrada, lê a saída até o fim do processo e remove o container.
/// Remove o container em todo caminho, inclusive em erro ou prazo.
pub async fn troca_leitura(
    docker: &Docker,
    imagem: &str,
    montagem: &str,
    pedido: &Value,
    limite: Duration,
) -> Result<(Value, Vec<u8>), String> {
    use bollard::container::AttachContainerOptions;

    let nome = format!("verticelab-aux-{:016x}", rand::random::<u64>());
    let mut config = monta_config(imagem, &configura_leitura(montagem));
    config.open_stdin = Some(true);
    config.attach_stdin = Some(true);
    config.attach_stdout = Some(true);
    config.attach_stderr = Some(true);
    config.tty = Some(false);
    docker
        .create_container(Some(CreateContainerOptions { name: nome.clone(), platform: None }), config)
        .await
        .map_err(|e| format!("auxiliar não criou: {e}"))?;
    let resultado = troca_com_container(docker, &nome, pedido, limite, AttachContainerOptions::<String> {
        stdin: Some(true),
        stdout: Some(true),
        stderr: Some(true),
        stream: Some(true),
        logs: None,
        detach_keys: None,
    })
    .await;
    let _ = docker
        .remove_container(&nome, Some(RemoveContainerOptions { force: true, v: true, link: false }))
        .await;
    resultado
}

async fn troca_com_container(
    docker: &Docker,
    nome: &str,
    pedido: &Value,
    limite: Duration,
    anexo: bollard::container::AttachContainerOptions<String>,
) -> Result<(Value, Vec<u8>), String> {
    troca_com_container_bytes(docker, nome, pedido_linha(pedido), limite, anexo).await
}

/// Igual a `troca_com_container`, mas manda bytes prontos: a linha de pedido e, na escrita, o conteúdo.
async fn troca_com_container_bytes(
    docker: &Docker,
    nome: &str,
    entrada: Vec<u8>,
    limite: Duration,
    anexo: bollard::container::AttachContainerOptions<String>,
) -> Result<(Value, Vec<u8>), String> {
    use tokio::io::AsyncWriteExt;

    let mut conexao = docker.attach_container(nome, Some(anexo)).await.map_err(|e| format!("auxiliar não anexou: {e}"))?;
    docker.start_container::<String>(nome, None).await.map_err(|e| format!("auxiliar não iniciou: {e}"))?;
    let _ = conexao.input.write_all(&entrada).await;
    let mut saida = Vec::new();
    let mut erro = Vec::new();
    let leitura = async {
        while let Some(item) = conexao.output.next().await {
            match item.map_err(|e| e.to_string())? {
                LogOutput::StdOut { message } => saida.extend_from_slice(&message),
                LogOutput::StdErr { message } => {
                    if erro.len() < LIMITE_STDERR {
                        erro.extend_from_slice(&message[..message.len().min(LIMITE_STDERR - erro.len())]);
                    }
                }
                _ => {}
            }
        }
        Ok::<(), String>(())
    };
    match tokio::time::timeout(limite, leitura).await {
        Err(_) => return Err(format!("não terminou em {} s", limite.as_secs())),
        Ok(Err(e)) => return Err(e),
        Ok(Ok(())) => {}
    }
    if saida.is_empty() && !erro.is_empty() {
        return Err(String::from_utf8_lossy(&erro).trim().to_string());
    }
    separa_resposta(&saida)
}

#[cfg(test)]
mod troca_tests {
    use super::*;

    #[test]
    fn pedido_vai_como_uma_linha_json() {
        let bytes = pedido_linha(&json!({"op": "list", "parts": ["app"]}));
        assert_eq!(bytes.last(), Some(&b'\n'));
        assert_eq!(bytes.iter().filter(|b| **b == b'\n').count(), 1);
        let ida: Value = serde_json::from_slice(&bytes[..bytes.len() - 1]).unwrap();
        assert_eq!(ida["op"], "list");
    }

    #[test]
    fn separa_cabecalho_e_corpo() {
        let (cab, corpo) = separa_resposta(b"{\"entries\":[],\"truncated\":false}\nabc").unwrap();
        assert_eq!(cab["truncated"], false);
        assert_eq!(corpo, b"abc");
    }

    #[test]
    fn sem_quebra_de_linha_nao_ha_resposta() {
        assert_eq!(separa_resposta(b"{\"op\":1}").unwrap_err(), "sem resposta");
        assert_eq!(separa_resposta(b"").unwrap_err(), "sem resposta");
    }

    #[test]
    fn cabecalho_invalido_e_recusado() {
        assert!(separa_resposta(b"nao json\n").is_err());
    }

    #[test]
    fn erro_do_agente_chega_no_cabecalho() {
        let (cab, corpo) = separa_resposta(b"{\"error\":\"link\"}\n").unwrap();
        assert_eq!(cab["error"], "link");
        assert!(corpo.is_empty());
    }

    #[test]
    fn leitura_sem_rede_so_leitura_sem_privilegio() {
        let cfg = monta_config("imagem:1", &configura_leitura("/srv"));
        let host = cfg.host_config.unwrap();
        assert_eq!(host.network_mode.as_deref(), Some("none"));
        assert_eq!(host.readonly_rootfs, Some(true));
        assert_eq!(host.privileged, Some(false));
        assert_eq!(host.cap_add.unwrap(), vec!["DAC_READ_SEARCH".to_string()]);
        assert_eq!(host.cap_drop.unwrap(), vec!["ALL".to_string()]);
        assert_eq!(host.binds.unwrap(), vec!["/srv:/files:ro".to_string()]);
    }
}

/// Separa o cabeçalho da saída que chega em pedaços. O cabeçalho termina na primeira quebra de linha.
#[derive(Default)]
pub struct Cabecalho {
    buf: Vec<u8>,
    pronto: bool,
}

impl Cabecalho {
    /// Devolve o cabeçalho e o início do corpo quando a linha de cabeçalho termina neste pedaço.
    pub fn alimenta(&mut self, bytes: &[u8]) -> Result<Option<(Value, Vec<u8>)>, String> {
        if self.pronto {
            return Ok(None);
        }
        self.buf.extend_from_slice(bytes);
        let Some(fim) = self.buf.iter().position(|b| *b == b'\n') else {
            return Ok(None);
        };
        let cabecalho: Value = serde_json::from_slice(&self.buf[..fim]).map_err(|e| format!("resposta inválida: {e}"))?;
        let resto = self.buf[fim + 1..].to_vec();
        self.buf.clear();
        self.pronto = true;
        Ok(Some((cabecalho, resto)))
    }
}

#[cfg(test)]
mod cabecalho_em_pedacos {
    use super::*;

    #[test]
    fn cabecalho_partido_em_varios_pedacos() {
        let mut c = Cabecalho::default();
        assert!(c.alimenta(b"{\"size\":").unwrap().is_none());
        let (cab, resto) = c.alimenta(b"3}\nab").unwrap().unwrap();
        assert_eq!(cab["size"], 3);
        assert_eq!(resto, b"ab");
        assert!(c.alimenta(b"c").unwrap().is_none(), "depois do cabeçalho não devolve mais nada");
    }

    #[test]
    fn cabecalho_invalido_erra() {
        let mut c = Cabecalho::default();
        assert!(c.alimenta(b"nao json\n").is_err());
    }
}

/// Download em fluxo: o cabeçalho volta logo e o corpo chega em pedaços por `corpo`.
/// Quando quem recebe desiste (cliente desconectou), o container é removido na hora.
pub struct Fluxo {
    pub cabecalho: Value,
    pub corpo: tokio::sync::mpsc::Receiver<Result<Vec<u8>, String>>,
}

/// Sobe o auxiliar, envia o pedido e lê a saída até o fim, repassando o corpo em pedaços. Remove o container
/// no fim, no prazo, em erro ou quando quem lê o corpo não quer mais.
pub async fn troca_leitura_fluxo(
    docker: Docker,
    imagem: String,
    montagem: String,
    pedido: Value,
    limite: Duration,
) -> Result<Fluxo, String> {
    use bollard::container::AttachContainerOptions;
    use tokio::io::AsyncWriteExt;
    use tokio::sync::{mpsc, oneshot};

    let nome = format!("verticelab-aux-{:016x}", rand::random::<u64>());
    let mut config = monta_config(&imagem, &configura_leitura(&montagem));
    config.open_stdin = Some(true);
    config.attach_stdin = Some(true);
    config.attach_stdout = Some(true);
    config.attach_stderr = Some(true);
    config.tty = Some(false);
    docker
        .create_container(Some(CreateContainerOptions { name: nome.clone(), platform: None }), config)
        .await
        .map_err(|e| format!("auxiliar não criou: {e}"))?;
    let anexo = AttachContainerOptions::<String> {
        stdin: Some(true),
        stdout: Some(true),
        stderr: Some(true),
        stream: Some(true),
        logs: None,
        detach_keys: None,
    };
    let mut conexao = match docker.attach_container(&nome, Some(anexo)).await {
        Ok(c) => c,
        Err(e) => {
            let _ = docker.remove_container(&nome, Some(RemoveContainerOptions { force: true, v: true, link: false })).await;
            return Err(format!("auxiliar não anexou: {e}"));
        }
    };
    if let Err(e) = docker.start_container::<String>(&nome, None).await {
        let _ = docker.remove_container(&nome, Some(RemoveContainerOptions { force: true, v: true, link: false })).await;
        return Err(format!("auxiliar não iniciou: {e}"));
    }
    let _ = conexao.input.write_all(&pedido_linha(&pedido)).await;

    let (tx_cabecalho, rx_cabecalho) = oneshot::channel::<Result<Value, String>>();
    let (tx_corpo, rx_corpo) = mpsc::channel::<Result<Vec<u8>, String>>(8);
    tokio::spawn(async move {
        let mut tx_cabecalho = Some(tx_cabecalho);
        let mut cabecalho = Cabecalho::default();
        let prazo = tokio::time::Instant::now() + limite;
        let erro: Option<String> = loop {
            tokio::select! {
                _ = tokio::time::sleep_until(prazo) => break Some(format!("não terminou em {} s", limite.as_secs())),
                _ = tx_corpo.closed() => break None,
                item = conexao.output.next() => match item {
                    None => break None,
                    Some(Err(e)) => break Some(e.to_string()),
                    Some(Ok(LogOutput::StdOut { message })) => {
                        if let Some(sender) = tx_cabecalho.take() {
                            match cabecalho.alimenta(&message) {
                                Ok(Some((cab, resto))) => {
                                    let _ = sender.send(Ok(cab));
                                    if !resto.is_empty() && tx_corpo.send(Ok(resto)).await.is_err() {
                                        break None;
                                    }
                                }
                                Ok(None) => tx_cabecalho = Some(sender),
                                Err(e) => {
                                    let _ = sender.send(Err(e));
                                    break None;
                                }
                            }
                        } else if tx_corpo.send(Ok(message.to_vec())).await.is_err() {
                            break None;
                        }
                    }
                    Some(Ok(_)) => {}
                },
            }
        };
        if let Some(sender) = tx_cabecalho.take() {
            let _ = sender.send(Err(erro.clone().unwrap_or_else(|| "sem resposta do auxiliar".to_string())));
        } else if let Some(e) = erro {
            let _ = tx_corpo.send(Err(e)).await;
        }
        drop(conexao);
        let _ = docker.remove_container(&nome, Some(RemoveContainerOptions { force: true, v: true, link: false })).await;
    });

    let cabecalho = rx_cabecalho.await.map_err(|_| "auxiliar sem resposta".to_string())??;
    Ok(Fluxo { cabecalho, corpo: rx_corpo })
}

#[cfg(test)]
mod configura_escrita_testes {
    use super::*;

    #[test]
    fn escrita_monta_a_pasta_de_primeiro_nivel_isolada() {
        let cfg = configura_escrita("/srv").unwrap();
        assert_eq!(cfg["volumes"]["/srv"]["mode"], "rw");
        assert_eq!(cfg["volumes"]["/srv"]["bind"], "/files");
        assert_eq!(cfg["network_mode"], "none");
        assert_eq!(cfg["read_only"], true);
        assert_eq!(cfg["cap_drop"], json!(["ALL"]));
        assert_eq!(cfg["cap_add"], json!(["DAC_OVERRIDE", "CHOWN", "FOWNER"]));
    }

    #[test]
    fn escrita_recusa_raiz_subpasta_e_caminho_torto() {
        for ruim in ["", "/", "srv", "/srv/stacks", "/srv/", "/..", "/.", "//srv"] {
            assert!(configura_escrita(ruim).is_err(), "{ruim:?} não deveria montar");
        }
    }
}
