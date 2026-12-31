//! Paridade do agente de arquivos: `files_agent` em Rust contra `app/files_agent.py`, no mesmo pedido
//! e sobre a mesma pasta. Compara a resposta JSON e, para escrita (passos seguintes), o efeito no disco.
//! Sem Docker: os dois processos rodam aqui com a montagem apontada por VERTICELAB_AGENTE_MONTAGEM.

use std::io::Write;
use std::os::unix::ffi::OsStrExt;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};

use serde_json::{json, Value};

fn pasta_temporaria(nome: &str) -> PathBuf {
    let p = std::env::temp_dir().join(format!("agente-paridade-{nome}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&p);
    std::fs::create_dir_all(&p).unwrap();
    p
}

fn roda(programa: &[&str], montagem: &Path, pedido: &Value) -> Value {
    let mut cmd = if programa[0] == "python3" {
        let mut c = Command::new("python3");
        c.args(["-I", concat!(env!("CARGO_MANIFEST_DIR"), "/../app/files_agent.py")]);
        c
    } else {
        Command::new(programa[0])
    };
    let mut filho = cmd
        .env("VERTICELAB_AGENTE_MONTAGEM", montagem)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .expect("agente não iniciou");
    {
        let mut entrada = filho.stdin.take().unwrap();
        writeln!(entrada, "{pedido}").unwrap();
    }
    let saida = filho.wait_with_output().unwrap();
    let primeira = saida.stdout.split(|b| *b == b'\n').next().unwrap_or(b"");
    serde_json::from_slice(primeira)
        .unwrap_or_else(|_| panic!("saída inválida: {}", String::from_utf8_lossy(&saida.stdout)))
}

fn rust() -> [&'static str; 1] {
    [env!("CARGO_BIN_EXE_files_agent")]
}

fn compara_listagem(montagem: &Path, partes: &[&str]) -> (Value, Value) {
    let pedido = json!({"op": "list", "parts": partes});
    let py = roda(&["python3"], montagem, &pedido);
    let rs = roda(&rust(), montagem, &pedido);
    assert_eq!(py, rs, "partes {partes:?}");
    (py, rs)
}

#[test]
fn listagem_igual_ao_python() {
    let base = pasta_temporaria("lista");
    std::fs::create_dir_all(base.join("app")).unwrap();
    std::fs::write(base.join("compose.yml"), b"services: {}\n").unwrap();
    std::fs::write(base.join("vazio.txt"), b"").unwrap();
    std::os::unix::fs::symlink("/etc", base.join("link-fora")).unwrap();
    std::fs::write(base.join("acentuação.txt"), b"x").unwrap();
    // Nome que não é UTF-8: aparece, mas como "other".
    let bruto = std::ffi::OsStr::from_bytes(b"byte-\xff.bin");
    std::fs::write(base.join(bruto), b"y").unwrap();
    std::fs::write(base.join("arquivo"), b"z").unwrap();

    // Raiz, pasta, pasta vazia, link no meio, arquivo no meio, inexistente.
    let (py, _) = compara_listagem(&base, &[]);
    assert!(py["entries"].as_array().unwrap().len() >= 6);
    compara_listagem(&base, &["app"]);
    compara_listagem(&base, &["link-fora"]);
    compara_listagem(&base, &["arquivo"]);
    compara_listagem(&base, &["nao-existe"]);
    compara_listagem(&base, &["link-fora", "x"]);
    compara_listagem(&base, &["arquivo", "x"]);
}

#[test]
fn listagem_truncada_igual_ao_python() {
    let base = pasta_temporaria("muitos");
    for i in 0..2001 {
        std::fs::write(base.join(format!("f{i:04}")), b"").unwrap();
    }
    let (py, rs) = compara_listagem(&base, &[]);
    assert_eq!(py["truncated"], true);
    assert_eq!(rs["entries"].as_array().unwrap().len(), 2000);
}

/// Como `roda`, mas devolve a linha de cabeçalho e o corpo que vem depois dela, byte a byte.
fn roda_com_corpo(programa: &[&str], montagem: &Path, pedido: &Value) -> (Value, Vec<u8>) {
    let mut cmd = if programa[0] == "python3" {
        let mut c = Command::new("python3");
        c.args(["-I", concat!(env!("CARGO_MANIFEST_DIR"), "/../app/files_agent.py")]);
        c
    } else {
        Command::new(programa[0])
    };
    let mut filho = cmd
        .env("VERTICELAB_AGENTE_MONTAGEM", montagem)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .expect("agente não iniciou");
    {
        let mut entrada = filho.stdin.take().unwrap();
        writeln!(entrada, "{pedido}").unwrap();
    }
    let saida = filho.wait_with_output().unwrap();
    let corte = saida.stdout.iter().position(|b| *b == b'\n').unwrap_or(saida.stdout.len());
    let cabecalho = serde_json::from_slice(&saida.stdout[..corte])
        .unwrap_or_else(|_| panic!("cabeçalho inválido: {}", String::from_utf8_lossy(&saida.stdout)));
    let corpo = saida.stdout.get(corte + 1..).unwrap_or(&[]).to_vec();
    (cabecalho, corpo)
}

fn compara_leitura(montagem: &Path, op: &str, partes: &[&str], limite: u64) {
    let pedido = json!({"op": op, "parts": partes, "limit": limite});
    let (py_h, py_c) = roda_com_corpo(&["python3"], montagem, &pedido);
    let (rs_h, rs_c) = roda_com_corpo(&rust(), montagem, &pedido);
    assert_eq!(py_h, rs_h, "{op} {partes:?} cabeçalho");
    assert_eq!(py_c, rs_c, "{op} {partes:?} corpo");
}

#[test]
fn leitura_e_download_iguais_ao_python() {
    let base = pasta_temporaria("leitura");
    std::fs::create_dir_all(base.join("app")).unwrap();
    std::fs::write(base.join("compose.yml"), b"services:\n  web: {}\n").unwrap();
    std::fs::write(base.join("vazio.txt"), b"").unwrap();
    std::fs::write(base.join("grande.bin"), vec![b'g'; 700 * 1024]).unwrap();
    std::fs::write(base.join("acentuação.txt"), "çã".as_bytes()).unwrap();
    std::os::unix::fs::symlink("/etc/hostname", base.join("link-fora")).unwrap();
    std::os::unix::fs::symlink("/etc", base.join("pasta-link")).unwrap();
    std::fs::write(base.join("arquivo"), b"z").unwrap();
    let fifo = base.join("fifo");
    assert!(Command::new("mkfifo").arg(&fifo).status().unwrap().success());

    for op in ["read", "download"] {
        for (partes, limite) in [
            (vec!["compose.yml"], 1 << 20),
            (vec!["vazio.txt"], 1 << 20),
            (vec!["acentuação.txt"], 1 << 20),
            (vec!["app", "x"], 1 << 20),
            (vec!["compose.yml"], 4), // acima do limite
            (vec!["nao-existe"], 1 << 20),
            (vec!["app"], 1 << 20), // pasta: não é arquivo
            (vec!["link-fora"], 1 << 20), // link no fim do caminho
            (vec!["pasta-link", "x"], 1 << 20), // link no meio
            (vec!["arquivo", "x"], 1 << 20), // arquivo no meio
            (vec!["fifo"], 1 << 20), // FIFO não trava nem vira arquivo
        ] {
            compara_leitura(&base, op, &partes, limite);
        }
    }
    // Download acima de um pedaço: o corpo chega inteiro e na mesma ordem.
    compara_leitura(&base, "download", &["grande.bin"], 0);
}
