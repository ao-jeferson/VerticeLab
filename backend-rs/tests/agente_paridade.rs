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

/// Igual a `roda_com_corpo`, mas manda o conteúdo enviado depois do pedido (upload).
fn roda_com_entrada(programa: &[&str], montagem: &Path, pedido: &Value, corpo: &[u8]) -> (Value, Vec<u8>) {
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
        let _ = entrada.write_all(corpo);
    }
    let saida = filho.wait_with_output().unwrap();
    let corte = saida.stdout.iter().position(|b| *b == b'\n').unwrap_or(saida.stdout.len());
    let cabecalho = serde_json::from_slice(&saida.stdout[..corte])
        .unwrap_or_else(|_| panic!("cabeçalho inválido: {}", String::from_utf8_lossy(&saida.stdout)));
    (cabecalho, saida.stdout.get(corte + 1..).unwrap_or(&[]).to_vec())
}

/// Foto do disco da pasta: caminho relativo -> (tipo, conteúdo ou destino do link, modo). Não segue links.
fn foto(raiz: &Path) -> std::collections::BTreeMap<String, String> {
    use std::collections::BTreeMap;
    let mut saida = BTreeMap::new();
    fn anda(base: &Path, atual: &Path, saida: &mut BTreeMap<String, String>) {
        let mut itens: Vec<_> = std::fs::read_dir(atual).unwrap().map(|e| e.unwrap().path()).collect();
        itens.sort();
        for item in itens {
            let rel = item.strip_prefix(base).unwrap().to_string_lossy().into_owned();
            let meta = std::fs::symlink_metadata(&item).unwrap();
            let modo = std::os::unix::fs::PermissionsExt::mode(&meta.permissions()) & 0o7777;
            if meta.file_type().is_symlink() {
                let alvo = std::fs::read_link(&item).unwrap();
                saida.insert(rel, format!("link -> {}", alvo.display()));
            } else if meta.is_dir() {
                saida.insert(rel.clone(), format!("dir {modo:o}"));
                anda(base, &item, saida);
            } else {
                let dados = std::fs::read(&item).unwrap();
                use std::hash::{Hash, Hasher};
                let mut h = std::collections::hash_map::DefaultHasher::new();
                dados.hash(&mut h);
                saida.insert(rel, format!("file {modo:o} {} {:x}", dados.len(), h.finish()));
            }
        }
    }
    anda(raiz, raiz, &mut saida);
    saida
}

fn monta_base(nome: &str) -> PathBuf {
    let base = pasta_temporaria(nome);
    std::fs::create_dir_all(base.join("pasta/sub")).unwrap();
    std::fs::write(base.join("pasta/sub/a.txt"), b"alfa").unwrap();
    std::fs::write(base.join("arquivo.txt"), b"antigo").unwrap();
    std::fs::write(base.join("vazio"), b"").unwrap();
    std::os::unix::fs::symlink("/etc/hostname", base.join("link-fora")).unwrap();
    std::os::unix::fs::symlink("/etc", base.join("pasta/link-dentro")).unwrap();
    base
}

/// Roda a mesma operação de escrita nas duas cópias da mesma árvore e compara cabeçalho e árvore final.
fn compara_escrita(nome: &str, pedido: Value, corpo: &[u8]) -> Value {
    let py_base = monta_base(&format!("{nome}-py"));
    let rs_base = monta_base(&format!("{nome}-rs"));
    let (py_h, _) = roda_com_entrada(&["python3"], &py_base, &pedido, corpo);
    let (rs_h, _) = roda_com_entrada(&rust(), &rs_base, &pedido, corpo);
    assert_eq!(py_h, rs_h, "{nome}: cabeçalho");
    assert_eq!(foto(&py_base), foto(&rs_base), "{nome}: efeito no disco");
    py_h
}

#[test]
fn criar_igual_ao_python() {
    let partes = |v: &[&str]| json!(v);
    assert_eq!(compara_escrita("cria-dir", json!({"op":"create","kind":"dir","parts":partes(&["pasta","nova"])}), b"").get("error"), None);
    compara_escrita("cria-arq", json!({"op":"create","kind":"file","parts":partes(&["pasta","novo.txt"])}), b"");
    compara_escrita("cria-existe", json!({"op":"create","kind":"file","parts":partes(&["arquivo.txt"])}), b"");
    compara_escrita("cria-dir-existe", json!({"op":"create","kind":"dir","parts":partes(&["pasta"])}), b"");
    compara_escrita("cria-pai-nao", json!({"op":"create","kind":"file","parts":partes(&["nao","x"])}), b"");
    compara_escrita("cria-pai-arq", json!({"op":"create","kind":"file","parts":partes(&["arquivo.txt","x"])}), b"");
    compara_escrita("cria-pai-link", json!({"op":"create","kind":"file","parts":partes(&["link-fora","x"])}), b"");
}

#[test]
fn enviar_igual_ao_python() {
    let partes = |v: &[&str]| json!(v);
    compara_escrita("env-novo", json!({"op":"upload","size":4,"overwrite":false,"parts":partes(&["novo.bin"])}), b"oi!!");
    compara_escrita("env-sobrescreve", json!({"op":"upload","size":5,"overwrite":true,"parts":partes(&["arquivo.txt"])}), b"novo!");
    compara_escrita("env-nao-sobrescreve", json!({"op":"upload","size":5,"overwrite":false,"parts":partes(&["arquivo.txt"])}), b"novo!");
    compara_escrita("env-sobre-pasta", json!({"op":"upload","size":1,"overwrite":true,"parts":partes(&["pasta"])}), b"x");
    compara_escrita("env-sobre-link", json!({"op":"upload","size":1,"overwrite":true,"parts":partes(&["link-fora"])}), b"x");
    compara_escrita("env-incompleto", json!({"op":"upload","size":10,"overwrite":false,"parts":partes(&["meio.bin"])}), b"abcd");
    compara_escrita("env-pai-link", json!({"op":"upload","size":1,"overwrite":false,"parts":partes(&["link-fora","x"])}), b"x");
    let grande = vec![b'g'; 600 * 1024];
    compara_escrita("env-grande", json!({"op":"upload","size":grande.len(),"overwrite":true,"parts":partes(&["grande.bin"])}), &grande);
}

#[test]
fn apagar_igual_ao_python() {
    let partes = |v: &[&str]| json!(v);
    compara_escrita("apaga-arq", json!({"op":"delete","parts":partes(&["arquivo.txt"])}), b"");
    compara_escrita("apaga-link", json!({"op":"delete","parts":partes(&["link-fora"])}), b"");
    compara_escrita("apaga-pasta", json!({"op":"delete","parts":partes(&["pasta"])}), b"");
    compara_escrita("apaga-nao-existe", json!({"op":"delete","parts":partes(&["nao-existe"])}), b"");
}
