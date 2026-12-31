//! Agente de arquivos do container auxiliar, em Rust. Substitui `app/files_agent.py` um passo de cada vez.
//!
//! Mesmo protocolo do Python: uma linha JSON na entrada, uma linha JSON na saída.
//! Cada parte do caminho é aberta a partir da pasta anterior com O_NOFOLLOW, então um link
//! simbólico em qualquer ponto é recusado. Passo 1: operação `list`.

use std::ffi::{CStr, CString};
use std::io::{BufRead, Write};

use serde_json::{json, Value};

/// Mesmo limite de `files_agent.py`.
const MAX_ENTRADAS: usize = 2000;
/// Tamanho de cada pedaço no download, como `CHUNK` do Python.
const PEDACO: usize = 256 * 1024;

/// O que sai depois da linha de cabeçalho: nada, bytes prontos, ou um arquivo a ser transmitido.
enum Corpo {
    Nada,
    Bytes(Vec<u8>),
    Arquivo { pasta: Pasta, tamanho: u64 },
}

/// Pasta montada no container. O teste de paridade aponta outra pasta pela variável de ambiente
/// `VERTICELAB_AGENTE_MONTAGEM`, que o container nunca recebe.
fn montagem() -> String {
    std::env::var("VERTICELAB_AGENTE_MONTAGEM").unwrap_or_else(|_| "/files".to_string())
}

/// Erro de pedido: o código que `host_files.py` traduz, e o texto do sistema quando houver.
#[derive(Debug)]
struct Erro {
    codigo: String,
    detalhe: Option<String>,
}

fn codigo_do_errno(errno: i32) -> &'static str {
    match errno {
        libc::ENOENT => "not_found",
        libc::EEXIST => "exists",
        libc::ENOTDIR => "not_dir",
        libc::EISDIR => "not_file",
        libc::ELOOP => "link",
        libc::EACCES | libc::EPERM => "denied",
        libc::EROFS => "read_only",
        libc::ENOSPC | libc::EDQUOT => "no_space",
        libc::ENAMETOOLONG => "bad_name",
        libc::EBUSY => "mounted",
        _ => "failed",
    }
}

/// Texto do sistema como o Python: sem o sufixo "(os error N)" do Rust.
fn texto_do_errno(errno: i32) -> String {
    let texto = std::io::Error::from_raw_os_error(errno).to_string();
    match texto.rfind(" (os error") {
        Some(i) => texto[..i].to_string(),
        None => texto,
    }
}

fn erro_do_sistema(errno: i32) -> Erro {
    Erro { codigo: codigo_do_errno(errno).to_string(), detalhe: Some(texto_do_errno(errno)) }
}

fn recusado(codigo: &str) -> Erro {
    Erro { codigo: codigo.to_string(), detalhe: None }
}

fn ultimo_errno() -> i32 {
    std::io::Error::last_os_error().raw_os_error().unwrap_or(0)
}

/// Descritor de pasta que fecha sozinho ao sair de escopo.
struct Pasta(i32);

impl Drop for Pasta {
    fn drop(&mut self) {
        // SAFETY: o descritor foi aberto por nós e ainda não foi fechado.
        unsafe { libc::close(self.0) };
    }
}

/// Abre a pasta do caminho a partir da montagem, parte por parte, sem seguir links.
fn abre_pasta(partes: &[String]) -> Result<Pasta, Erro> {
    let raiz = CString::new(montagem()).map_err(|_| recusado("bad_name"))?;
    // SAFETY: caminho terminado em NUL; flags de leitura de pasta.
    let fd = unsafe { libc::open(raiz.as_ptr(), libc::O_RDONLY | libc::O_DIRECTORY | libc::O_CLOEXEC) };
    if fd < 0 {
        return Err(erro_do_sistema(ultimo_errno()));
    }
    let mut atual = Pasta(fd);
    for parte in partes {
        let nome = CString::new(parte.as_bytes()).map_err(|_| recusado("bad_name"))?;
        // SAFETY: descritor válido da pasta atual; nome terminado em NUL.
        let filho = unsafe {
            libc::openat(
                atual.0,
                nome.as_ptr(),
                libc::O_RDONLY | libc::O_DIRECTORY | libc::O_NOFOLLOW | libc::O_CLOEXEC,
            )
        };
        if filho < 0 {
            let errno = ultimo_errno();
            if errno == libc::ENOTDIR {
                // Como no Python: link no meio do caminho vira "link", o resto vira "not_dir".
                let mut info: libc::stat = unsafe { std::mem::zeroed() };
                // SAFETY: ponteiros válidos para o nome e a estrutura de retorno.
                let ok = unsafe {
                    libc::fstatat(atual.0, nome.as_ptr(), &mut info, libc::AT_SYMLINK_NOFOLLOW)
                } == 0;
                let link = ok && (info.st_mode & libc::S_IFMT) == libc::S_IFLNK;
                return Err(recusado(if link { "link" } else { "not_dir" }));
            }
            return Err(erro_do_sistema(errno));
        }
        atual = Pasta(filho);
    }
    Ok(atual)
}

/// Abre um arquivo comum para leitura: sem seguir link, sem travar em FIFO, e só se for regular.
fn abre_arquivo(partes: &[String]) -> Result<(Pasta, libc::stat), Erro> {
    let (ultimo, pais) = partes.split_last().ok_or_else(|| recusado("not_file"))?;
    let pasta = abre_pasta(pais)?;
    let nome = CString::new(ultimo.as_bytes()).map_err(|_| recusado("bad_name"))?;
    // SAFETY: descritor da pasta válido; nome terminado em NUL.
    let fd = unsafe {
        libc::openat(
            pasta.0,
            nome.as_ptr(),
            libc::O_RDONLY | libc::O_NOFOLLOW | libc::O_NONBLOCK | libc::O_CLOEXEC,
        )
    };
    if fd < 0 {
        return Err(erro_do_sistema(ultimo_errno()));
    }
    let arquivo = Pasta(fd);
    let mut info: libc::stat = unsafe { std::mem::zeroed() };
    // SAFETY: fd aberto acima; info é uma estrutura de retorno válida.
    if unsafe { libc::fstat(arquivo.0, &mut info) } != 0 {
        return Err(erro_do_sistema(ultimo_errno()));
    }
    if (info.st_mode & libc::S_IFMT) != libc::S_IFREG {
        return Err(recusado("not_file"));
    }
    Ok((arquivo, info))
}

/// Versão como o Python: mtime em nanossegundos, um traço e o tamanho.
fn versao(info: &libc::stat) -> String {
    let ns = info.st_mtime * 1_000_000_000 + info.st_mtime_nsec;
    format!("{ns}-{}", info.st_size)
}

fn le_partes(req: &Value) -> Vec<String> {
    req.get("parts")
        .and_then(Value::as_array)
        .map(|v| v.iter().filter_map(|p| p.as_str().map(str::to_string)).collect())
        .unwrap_or_default()
}

fn le_limite(req: &Value) -> u64 {
    req.get("limit").and_then(Value::as_u64).unwrap_or(0)
}

fn le_arquivo(req: &Value) -> Result<(Value, Corpo), Erro> {
    let (arquivo, info) = abre_arquivo(&le_partes(req))?;
    let tamanho = info.st_size as u64;
    let limite = le_limite(req);
    if tamanho > limite {
        return Err(recusado("too_big"));
    }
    let mut dados = vec![0u8; tamanho as usize];
    let mut lidos = 0usize;
    while lidos < dados.len() {
        // SAFETY: o buffer tem espaço para o que falta; fd é o arquivo aberto.
        let n = unsafe {
            libc::read(arquivo.0, dados[lidos..].as_mut_ptr() as *mut libc::c_void, dados.len() - lidos)
        };
        if n < 0 {
            return Err(erro_do_sistema(ultimo_errno()));
        }
        if n == 0 {
            break;
        }
        lidos += n as usize;
    }
    dados.truncate(lidos);
    let cabecalho = json!({"size": lidos, "mtime": info.st_mtime, "version": versao(&info)});
    Ok((cabecalho, Corpo::Bytes(dados)))
}

fn baixa(req: &Value) -> Result<(Value, Corpo), Erro> {
    let (arquivo, info) = abre_arquivo(&le_partes(req))?;
    let tamanho = info.st_size as u64;
    Ok((json!({"size": tamanho}), Corpo::Arquivo { pasta: arquivo, tamanho }))
}

fn tipo_do_modo(modo: u32) -> &'static str {
    match modo & libc::S_IFMT {
        libc::S_IFDIR => "dir",
        libc::S_IFREG => "file",
        libc::S_IFLNK => "link",
        _ => "other",
    }
}

fn lista(req: &Value) -> Result<Value, Erro> {
    let partes: Vec<String> = req
        .get("parts")
        .and_then(Value::as_array)
        .map(|v| v.iter().filter_map(|p| p.as_str().map(str::to_string)).collect())
        .unwrap_or_default();
    let pasta = abre_pasta(&partes)?;
    // SAFETY: duplicamos o descritor, porque fdopendir passa a dono do que recebe.
    let copia = unsafe { libc::dup(pasta.0) };
    if copia < 0 {
        return Err(erro_do_sistema(ultimo_errno()));
    }
    // SAFETY: copia é um descritor de pasta válido; fdopendir assume a posse dele.
    let dir = unsafe { libc::fdopendir(copia) };
    if dir.is_null() {
        let errno = ultimo_errno();
        // SAFETY: a cópia não foi assumida pelo fdopendir, então a fechamos aqui.
        unsafe { libc::close(copia) };
        return Err(erro_do_sistema(errno));
    }
    let mut entradas: Vec<Value> = Vec::new();
    let mut truncado = false;
    loop {
        // SAFETY: dir é um DIR válido até closedir.
        let item = unsafe { libc::readdir(dir) };
        if item.is_null() {
            break;
        }
        // SAFETY: d_name é terminado em NUL pelo sistema.
        let bruto = unsafe { CStr::from_ptr((*item).d_name.as_ptr()) }.to_bytes();
        if bruto == b"." || bruto == b".." {
            continue;
        }
        if entradas.len() == MAX_ENTRADAS {
            truncado = true;
            break;
        }
        let Ok(nome_c) = CString::new(bruto) else { continue };
        let mut info: libc::stat = unsafe { std::mem::zeroed() };
        // SAFETY: descritor da pasta aberta e nome do item; sem seguir links.
        let ok = unsafe {
            libc::fstatat(pasta.0, nome_c.as_ptr(), &mut info, libc::AT_SYMLINK_NOFOLLOW)
        } == 0;
        if !ok {
            continue; // Sumiu durante a leitura.
        }
        // Nome que não é UTF-8 aparece, mas não abre: como no Python, vira "other".
        let (nome, tipo) = match std::str::from_utf8(bruto) {
            Ok(texto) => (texto.to_string(), tipo_do_modo(info.st_mode as u32)),
            Err(_) => (String::from_utf8_lossy(bruto).into_owned(), "other"),
        };
        entradas.push(json!({
            "name": nome,
            "kind": tipo,
            "size": info.st_size,
            "mtime": info.st_mtime,
        }));
    }
    // SAFETY: dir foi aberto por fdopendir e não é usado depois.
    unsafe { libc::closedir(dir) };
    Ok(json!({"entries": entradas, "truncated": truncado}))
}

fn responde(req: &Value) -> Result<(Value, Corpo), Erro> {
    let op = req.get("op").and_then(Value::as_str).unwrap_or("");
    match op {
        "list" => lista(req).map(|v| (v, Corpo::Nada)),
        "read" => le_arquivo(req),
        "download" => baixa(req),
        _ => Err(recusado("unknown_op")),
    }
}

fn erro_em_json(erro: Erro) -> Value {
    match erro {
        Erro { codigo, detalhe: Some(texto) } => json!({"error": codigo, "detail": texto}),
        Erro { codigo, detalhe: None } => json!({"error": codigo}),
    }
}

fn main() {
    let mut linha = String::new();
    let _ = std::io::stdin().lock().read_line(&mut linha);
    let mut saida = std::io::stdout().lock();
    let resultado = match serde_json::from_str::<Value>(&linha) {
        Ok(req) => responde(&req),
        Err(_) => Err(recusado("failed")),
    };
    match resultado {
        Ok((cabecalho, corpo)) => {
            let _ = writeln!(saida, "{cabecalho}");
            match corpo {
                Corpo::Nada => {}
                Corpo::Bytes(dados) => {
                    let _ = saida.write_all(&dados);
                }
                Corpo::Arquivo { pasta, tamanho } => {
                    // Lê o arquivo aberto em pedaços, até o tamanho anunciado no cabeçalho.
                    let mut falta = tamanho;
                    let mut pedaco = vec![0u8; PEDACO];
                    while falta > 0 {
                        let quer = falta.min(PEDACO as u64) as usize;
                        // SAFETY: o buffer tem pelo menos `quer` bytes; fd é o arquivo aberto.
                        let n = unsafe {
                            libc::read(pasta.0, pedaco.as_mut_ptr() as *mut libc::c_void, quer)
                        };
                        if n <= 0 {
                            break;
                        }
                        let n = n as usize;
                        let _ = saida.write_all(&pedaco[..n]);
                        falta -= n as u64;
                    }
                }
            }
        }
        Err(erro) => {
            let _ = writeln!(saida, "{}", erro_em_json(erro));
        }
    }
    let _ = saida.flush();
}
