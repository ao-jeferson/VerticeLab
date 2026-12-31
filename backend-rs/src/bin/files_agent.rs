//! Agente de arquivos do container auxiliar, em Rust. Substitui `app/files_agent.py` um passo de cada vez.
//!
//! Mesmo protocolo do Python: uma linha JSON na entrada, uma linha JSON na saída.
//! Cada parte do caminho é aberta a partir da pasta anterior com O_NOFOLLOW, então um link
//! simbólico em qualquer ponto é recusado. Passo 1: operação `list`.

use std::ffi::{CStr, CString};
use std::io::{BufRead, Write};
use std::os::unix::ffi::OsStrExt;

use serde_json::{json, Value};

/// Mesmo limite de `files_agent.py`.
const MAX_ENTRADAS: usize = 2000;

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

fn responde(req: &Value) -> Value {
    let op = req.get("op").and_then(Value::as_str).unwrap_or("");
    let resultado = match op {
        "list" => lista(req),
        _ => Err(recusado("unknown_op")),
    };
    match resultado {
        Ok(v) => v,
        Err(Erro { codigo, detalhe: Some(texto) }) => json!({"error": codigo, "detail": texto}),
        Err(Erro { codigo, detalhe: None }) => json!({"error": codigo}),
    }
}

fn main() {
    let mut linha = String::new();
    let _ = std::io::stdin().lock().read_line(&mut linha);
    let resposta = match serde_json::from_str::<Value>(&linha) {
        Ok(req) => responde(&req),
        Err(_) => json!({"error": "failed"}),
    };
    let mut saida = std::io::stdout().lock();
    let _ = writeln!(saida, "{resposta}");
    let _ = saida.flush();
}
