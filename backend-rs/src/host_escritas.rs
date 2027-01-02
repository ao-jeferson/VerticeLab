//! Escritas do host (família 7), iguais a app/api/host.py com host_admin.py, host_storage.py e host_union.py:
//! nome, fuso, atualizações, energia, serviços, limpezas, ajustes, pastas órfãs, unificação e uniões mergerfs.
//!
//! O núcleo (`atende`) recebe o host por um trait, para os testes rodarem com um host falso os casos de
//! tests/fixtures/host_escritas_casos.json, gerados pelas rotas reais do Python
//! (scripts/gera-fixture-host-escritas.py). Os comandos são os mesmos scripts fixos do Python; nada vindo
//! da tela vira texto de shell: os valores vão como argumento ($1).
//!
//! Fora daqui: panel-update (o atualizador do painel só muda com a volta automática provada) e
//! POST /api/host/disk-usage (o job e o estado vivem na memória do Python junto com o GET).
//! As rotas ficam em `pendentes` até a paridade do CI: o Python segue atendendo.

use axum::http::StatusCode;
use serde_json::{json, Map, Value};
use std::collections::HashMap;

use crate::validacao::{self, Erros};

// ---------- Scripts fixos: cópia exata dos do Python (o teste confere com a fixture) ----------

const UPDATE_UNIT: &str = "verticelab-update";

pub const HOSTNAME_SCRIPT: &str = r#"
set -e
old=$(hostnamectl --static)
hostnamectl set-hostname "$1"
# Sem o nome novo no /etc/hosts, o sudo demora e avisa que não resolve o host.
tmp=$(mktemp)
awk -v o="$old" -v n="$1" '
  $1 == "127.0.1.1" { found = 1; for (i = 2; i <= NF; i++) { if ($i == o) $i = n; else if (index($i, o ".") == 1) $i = n substr($i, length(o) + 1) } }
  { print }
  END { if (!found) print "127.0.1.1\t" n }
' /etc/hosts > "$tmp"
cat "$tmp" > /etc/hosts
rm -f "$tmp"
"#;

pub const CHECK_SCRIPT: &str = "apt-get -o DPkg::Lock::Timeout=60 update && touch /var/lib/apt/lists";

pub const UNIT_SCRIPT: &str = r#"
case "$(systemctl show verticelab-update -p SubState --value)" in
  running|start*) echo "Já existe uma atualização em andamento." >&2; exit 75;;
esac
systemctl stop verticelab-update.service 2>/dev/null
systemctl reset-failed verticelab-update.service 2>/dev/null
exec systemd-run --unit=verticelab-update --description="VerticeLab: atualizações" --remain-after-exit \
  --setenv=DEBIAN_FRONTEND=noninteractive --setenv=NEEDRESTART_SUSPEND=1 sh -c "$1"
"#;

pub const INSTALL_COMMAND: &str = "apt-get -o DPkg::Lock::Timeout=300 update && touch /var/lib/apt/lists && exec apt-get -y -o DPkg::Lock::Timeout=300 -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold upgrade --with-new-pkgs";

pub const AUTO_ON_COMMAND: &str = r#"
set -e
if ! command -v unattended-upgrade >/dev/null; then
  apt-get -o DPkg::Lock::Timeout=300 update && touch /var/lib/apt/lists
  apt-get -y -o DPkg::Lock::Timeout=300 install unattended-upgrades
fi
printf 'APT::Periodic::Enable "1";\nAPT::Periodic::Update-Package-Lists "1";\nAPT::Periodic::Unattended-Upgrade "1";\n' > /etc/apt/apt.conf.d/zz-verticelab-auto-upgrades
systemctl enable --now apt-daily.timer apt-daily-upgrade.timer
echo "Atualizações automáticas ligadas."
"#;

pub const AUTO_OFF_SCRIPT: &str = r#"printf 'APT::Periodic::Unattended-Upgrade "0";\n' > /etc/apt/apt.conf.d/zz-verticelab-auto-upgrades"#;

pub const TIMEZONE_SCRIPT: &str = r#"
if [ ! -f "/usr/share/zoneinfo/$1" ]; then
  echo "Este fuso não existe no servidor. Exemplo: America/Sao_Paulo." >&2; exit 64
fi
exec timedatectl set-timezone "$1"
"#;

pub const POWER_SCRIPT: &str = r#"
case "$(systemctl show verticelab-update -p SubState --value)" in
  running|start*) echo "Há uma atualização em andamento. Espere terminar." >&2; exit 75;;
esac
exec systemd-run --on-active=5 --timer-property=AccuracySec=1s systemctl "$1"
"#;

pub const RESTART_SCRIPT: &str = r#"exec systemctl restart -- "$1""#;

const GUARDA_ATUALIZACAO: &str = r#"
case "$(systemctl show verticelab-update -p SubState --value)" in
  running|start*) echo "Há uma atualização em andamento. Espere terminar." >&2; exit 75;;
esac
"#;

const TMP_FIND: &str = "find /tmp /var/tmp -xdev -type f -mtime +10 -atime +10 -not -path '*/systemd-private-*'";
const APT_FIND: &str = "find /var/cache/apt/archives -maxdepth 1 -name '*.deb'";
const SUM_SIZE: &str = "awk '{ s += $1 } END { print s + 0 }'";

/// Mesmo RUN_SCRIPTS de host_admin.py (a limpeza do Docker não tem script: poda pelo socket).
pub fn script_limpeza(item: &str) -> Option<String> {
    match item {
        "journal" => Some(
            r#"
before=$(du -sb /var/log/journal 2>/dev/null | cut -f1)
journalctl --vacuum-time=14d >/dev/null || exit 1
after=$(du -sb /var/log/journal 2>/dev/null | cut -f1)
echo "freed=$(( ${before:-0} - ${after:-0} ))"
"#
            .to_string(),
        ),
        "apt" => Some(format!(
            r#"{GUARDA_ATUALIZACAO}before=$({APT_FIND} -printf '%s\n' 2>/dev/null | {SUM_SIZE})
apt-get -o DPkg::Lock::Timeout=60 clean || exit 1
after=$({APT_FIND} -printf '%s\n' 2>/dev/null | {SUM_SIZE})
echo "freed=$(( ${{before:-0}} - ${{after:-0}} ))"
"#
        )),
        "tmp" => Some(format!(
            r#"
before=$({TMP_FIND} -printf '%s\n' 2>/dev/null | {SUM_SIZE})
{TMP_FIND} -delete 2>/dev/null
after=$({TMP_FIND} -printf '%s\n' 2>/dev/null | {SUM_SIZE})
echo "freed=$(( ${{before:-0}} - ${{after:-0}} ))"
exit 0
"#
        )),
        _ => None,
    }
}

/// Mesmo TUNING_ACTIONS de host_admin.py: id -> (título, comando fixo, prazo em segundos).
pub fn ajuste(id: &str) -> Option<(&'static str, String, u64)> {
    match id {
        "journal" => Some(("limpar logs do sistema com mais de 14 dias", format!("{GUARDA_ATUALIZACAO}exec journalctl --vacuum-time=14d"), 120)),
        "apt-cache" => Some(("limpar o cache do apt", format!("{GUARDA_ATUALIZACAO}exec apt-get -o DPkg::Lock::Timeout=300 clean"), 300)),
        "autoremove" => Some((
            "remover pacotes órfãos",
            format!("{GUARDA_ATUALIZACAO}exec env DEBIAN_FRONTEND=noninteractive apt-get -y -o DPkg::Lock::Timeout=300 autoremove"),
            900,
        )),
        _ => None,
    }
}

pub const ORPHAN_DELETE_SCRIPT: &str = r#"
case "$1" in ''|.|..|*/*) echo "Nome de pasta inválido." >&2; exit 64;; esac
exec rm -rf --one-file-system -- "/srv/stacks/$1"
"#;

pub const MOVE_SCRIPT: &str = r#"
case "$1" in /srv/*|/var/*|/home/*|/mnt/*|/media/*|/opt/*) ;; *) echo "Caminho fora da lista." >&2; exit 64;; esac
[ -e "$2" ] && { echo "Já existe $2 no destino." >&2; exit 64; }
exec mv -- "$1" "$2"
"#;

const MARCA_UNIAO: &str = "fsname=verticelab-union";
pub const OPCOES_UNIAO: &str = "defaults,allow_other,category.create=mfs,moveonenospc=true,fsname=verticelab-union";

pub const UNION_LIST_SCRIPT: &str = r#"
if command -v mergerfs >/dev/null 2>&1; then echo "mergerfs=1"; else echo "mergerfs=0"; fi
grep -F "fsname=verticelab-union" /etc/fstab 2>/dev/null || true
"#;

pub const UNION_MOUNT_SCRIPT: &str = r#"
set -e
target="$1"; shift
case "$target" in /srv/*|/mnt/*) ;; *) echo "Destino fora de /srv e /mnt." >&2; exit 64;; esac
if ! command -v mergerfs >/dev/null 2>&1; then
  echo "O mergerfs não está instalado no servidor. Instale pelo apt e tente de novo." >&2; exit 64
fi
if mountpoint -q "$target"; then echo "O destino já está montado." >&2; exit 64; fi
if grep -qF " $target fuse.mergerfs " /etc/fstab; then echo "Já existe uma união neste destino." >&2; exit 64; fi
src=$(IFS=:; echo "$*")
mkdir -p "$target"
mount -t fuse.mergerfs -o defaults,allow_other,category.create=mfs,moveonenospc=true,fsname=verticelab-union "$src" "$target"
printf '%s %s fuse.mergerfs defaults,allow_other,category.create=mfs,moveonenospc=true,fsname=verticelab-union 0 0\n' "$src" "$target" >> /etc/fstab
echo "União montada em $target."
"#;

pub const UNION_UNMOUNT_SCRIPT: &str = r#"
set -e
target="$1"
case "$target" in /srv/*|/mnt/*) ;; *) echo "Destino fora de /srv e /mnt." >&2; exit 64;; esac
if ! grep -qF " $target fuse.mergerfs " /etc/fstab || ! grep -qF "fsname=verticelab-union" /etc/fstab; then
  echo "Este destino não é uma união do VerticeLab." >&2; exit 64
fi
if mountpoint -q "$target"; then umount "$target"; fi
sed -i "\|^[^#]* $target fuse.mergerfs .*fsname=verticelab-union|d" /etc/fstab
echo "União desmontada. Os arquivos de cada disco ficaram como estavam."
"#;

// ---------- O host visto pelo núcleo ----------

/// Erro explicável ao usuário, como host_admin.HostError: status HTTP e mensagem.
pub type FalhaHost = (StatusCode, String);

/// O que o núcleo pede ao servidor. A implementação real usa o auxiliar e o socket do Docker;
/// a dos testes devolve as respostas da fixture e anota cada pedido.
pub(crate) trait Host {
    /// Script no host pelo auxiliar (host_admin._on_host): stdout ou (status, mensagem).
    async fn roda(&self, script: &str, args: &[String], prazo_s: u64) -> Result<String, FalhaHost>;
    /// GET /containers/json?all=1 (o mesmo formato do docker.api.containers).
    async fn containers(&self) -> Result<Value, String>;
    /// Poda das imagens (dangling=true só as sem nome) e depois do cache de build: bytes liberados.
    async fn poda_imagens(&self, dangling: bool) -> Result<i64, String>;
    async fn poda_build(&self) -> Result<i64, String>;
    /// Volumes do host (host_disks.host_volumes) e a leitura de SMART dos discos pedidos.
    fn volumes(&self) -> Vec<Value>;
    async fn smart(&self, discos: &[String]) -> Vec<Value>;
    /// (total, usado) em bytes do sistema de arquivos do ponto, ou None (shutil.disk_usage falhou).
    fn uso(&self, ponto: &str) -> Option<(u64, u64)>;
    /// Trava de uma ação por vez no servidor (o _LOCK do Python). None: outra ação em andamento.
    fn trava(&self) -> Option<Box<dyn Send>>;
    /// Registro de auditoria (host_admin.record): o arquivo e, fora do "pedido", o histórico.
    fn registra(&self, ator: &str, acao: &str, status: &str);
}

/// Resposta do núcleo: JSON, ou None para o 500 de texto puro do FastAPI (exceção sem tratamento).
pub type Resposta = (StatusCode, Option<Value>);

fn detalhe(status: StatusCode, msg: impl Into<String>) -> Resposta {
    (status, Some(json!({"detail": msg.into()})))
}

fn feito(msg: impl Into<String>) -> Resposta {
    (StatusCode::OK, Some(json!({"status": "ok", "message": msg.into()})))
}

const INTERNO: Resposta = (StatusCode::INTERNAL_SERVER_ERROR, None);

enum Falha {
    /// ValueError do Python: 400 com a mensagem.
    Valor(String),
    /// HostError: status e mensagem.
    Host(FalhaHost),
    /// Exceção que o FastAPI não trata: 500.
    Interna,
}

impl From<FalhaHost> for Falha {
    fn from(f: FalhaHost) -> Self {
        Falha::Host(f)
    }
}

/// Igual a _host_action: ValueError vira 400, HostError vira o status dele.
fn acao(msg: String, r: Result<(), Falha>) -> Resposta {
    match r {
        Ok(()) => feito(msg),
        Err(f) => falha(f),
    }
}

fn falha(f: Falha) -> Resposta {
    match f {
        Falha::Valor(m) => detalhe(StatusCode::BAD_REQUEST, m),
        Falha::Host((s, m)) => detalhe(s, m),
        Falha::Interna => INTERNO,
    }
}

/// Igual a host_admin._recorded: trava, registra o pedido, executa e registra o resultado.
async fn registrado<H: Host, F, Fut>(h: &H, ator: &str, acao: &str, f: F) -> Result<String, Falha>
where
    F: FnOnce() -> Fut,
    Fut: std::future::Future<Output = Result<String, FalhaHost>>,
{
    let Some(_trava) = h.trava() else {
        return Err(Falha::Host((StatusCode::CONFLICT, "Outra ação no servidor está em andamento.".into())));
    };
    h.registra(ator, acao, "pedido");
    match f().await {
        Ok(resumo) => {
            let status = if resumo.is_empty() { "aceito".to_string() } else { format!("aceito: {resumo}") };
            h.registra(ator, acao, &status);
            Ok(resumo)
        }
        Err((s, m)) => {
            h.registra(ator, acao, &format!("falhou: {m}"));
            Err(Falha::Host((s, m)))
        }
    }
}

/// Igual a host_admin._act: um script fixo, registrado.
async fn age<H: Host>(h: &H, ator: &str, acao: &str, script: &str, args: &[String], prazo: u64) -> Result<(), Falha> {
    registrado(h, ator, acao, || async { h.roda(script, args, prazo).await.map(|_| String::new()) }).await.map(|_| ())
}

// ---------- Regras puras (iguais ao Python) ----------

/// str.strip() do Python: também tira os separadores \x1c a \x1f, que o trim do Rust mantém.
fn strip_py(s: &str) -> &str {
    s.trim_matches(|c: char| c.is_whitespace() || ('\x1c'..='\x1f').contains(&c))
}

pub fn nome_valido(nome: &str) -> bool {
    regex::Regex::new(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$").map(|re| re.is_match(nome)).unwrap_or(false)
}

pub fn fuso_valido(fuso: &str) -> bool {
    regex::Regex::new(r"^[A-Za-z][A-Za-z0-9_+-]*(/[A-Za-z0-9_+-]+){0,2}$").map(|re| re.is_match(fuso)).unwrap_or(false)
}

/// f"{x:.0f}" / f"{x:.1f}" do Python: arredonda o valor binário exato, como o format do Rust.
pub fn human_size(bytes: i64) -> String {
    let mut size = bytes as f64;
    for unidade in ["B", "KB", "MB"] {
        if size < 1000.0 {
            return format!("{size:.0} {unidade}");
        }
        size /= 1000.0;
    }
    format!("{size:.1} GB").replace('.', ",")
}

/// Última linha "freed=N" da saída da limpeza, como _run_cleanup (negativo vira 0 no resumo).
fn liberado(saida: &str) -> i64 {
    let mut freed = 0;
    for linha in saida.lines() {
        if let Some(v) = linha.strip_prefix("freed=") {
            let digitos = v.strip_prefix('-').unwrap_or(v);
            if !digitos.is_empty() && digitos.chars().all(|c| c.is_ascii_digit()) {
                freed = v.parse().unwrap_or(0);
            }
        }
    }
    freed
}

/// Mesmo CLEANUPS do Python: título de cada limpeza (o log usa em minúsculas).
fn titulo_limpeza(item: &str) -> Option<String> {
    crate::host_limpeza::itens().into_iter().find(|(id, _, _)| *id == item).map(|(_, t, _)| t)
}

const RAIZES_UNIAO: [&str; 2] = ["/srv/", "/mnt/"];
const FS_UNIAO: [&str; 5] = ["ext2", "ext3", "ext4", "xfs", "btrfs"];
const MAX_RAMOS: usize = 8;

/// Igual a host_union._valid_target.
pub fn destino_valido(destino: &str) -> Result<&str, String> {
    let ok = regex::Regex::new(r"^/(srv|mnt)/[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+)*$").map(|re| re.is_match(destino)).unwrap_or(false);
    if !ok || destino.split('/').any(|p| p == "." || p == "..") {
        return Err("Destino inválido. Use um caminho como /srv/dados, só com letras, números, ponto, traço e barra.".into());
    }
    Ok(destino)
}

fn sob(caminho: &str, raiz: &str) -> bool {
    caminho == raiz.trim_end_matches('/') || caminho.starts_with(raiz)
}

/// json.dumps de um texto com ensure_ascii (o padrão do Python): fora do ASCII vira \uXXXX.
fn texto_json_ascii(s: &str) -> String {
    let mut saida = String::from("\"");
    for c in s.chars() {
        match c {
            '"' => saida.push_str("\\\""),
            '\\' => saida.push_str("\\\\"),
            '\n' => saida.push_str("\\n"),
            '\r' => saida.push_str("\\r"),
            '\t' => saida.push_str("\\t"),
            '\x08' => saida.push_str("\\b"),
            '\x0c' => saida.push_str("\\f"),
            c if (c as u32) < 0x20 || (c as u32) > 0x7e => {
                let mut buf = [0u16; 2];
                for u in c.encode_utf16(&mut buf) {
                    saida.push_str(&format!("\\u{u:04x}"));
                }
            }
            c => saida.push(c),
        }
    }
    saida.push('"');
    saida
}

/// Igual a host_union._digest: sha256 de json.dumps([sorted(branches), target]), 16 primeiros hex.
pub fn digest(ramos: &[String], destino: &str) -> String {
    use sha2::{Digest, Sha256};
    let mut ordenados = ramos.to_vec();
    ordenados.sort();
    let lista: Vec<String> = ordenados.iter().map(|r| texto_json_ascii(r)).collect();
    let texto = format!("[[{}], {}]", lista.join(", "), texto_json_ascii(destino));
    let hash = Sha256::digest(texto.as_bytes());
    hash.iter().take(8).map(|b| format!("{b:02x}")).collect()
}

/// round(x, 1) do Python para os tamanhos em GB e o percentual.
fn arredonda1(x: f64) -> f64 {
    format!("{x:.1}").parse().unwrap_or(x)
}

/// Igual a host_union._usage: tamanho e uso quando o volume não traz.
fn uso_do_volume<H: Host>(h: &H, volume: &Value) -> (Value, Value, Value) {
    if ["total_gb", "used_gb", "percent"].iter().all(|k| volume.get(*k).is_some()) {
        return (volume["total_gb"].clone(), volume["used_gb"].clone(), volume["percent"].clone());
    }
    match h.uso(volume["mount"].as_str().unwrap_or("")) {
        None => (Value::Null, Value::Null, Value::Null),
        Some((total, usado)) => {
            let percent = if total > 0 { json!(arredonda1(usado as f64 * 100.0 / total as f64)) } else { Value::Null };
            (json!(arredonda1(total as f64 / 1e9)), json!(arredonda1(usado as f64 / 1e9)), percent)
        }
    }
}

fn textos(v: &Value) -> Vec<String> {
    v.as_array().map(|a| a.iter().filter_map(|x| x.as_str().map(String::from)).collect()).unwrap_or_default()
}

fn positivo(v: &Value) -> bool {
    v.as_f64().is_some_and(|n| n > 0.0)
}

/// Igual a host_union.state a partir da saída do LIST_SCRIPT.
pub fn estado_unioes(saida: &str) -> (bool, Vec<Value>) {
    let linhas: Vec<&str> = saida.lines().collect();
    let instalado = linhas.first() == Some(&"mergerfs=1");
    let mut unioes = Vec::new();
    for linha in linhas.iter().skip(1) {
        let partes: Vec<&str> = linha.split_whitespace().collect();
        if partes.len() >= 2 && linha.contains(MARCA_UNIAO) {
            unioes.push(json!({"sources": partes[0].split(':').collect::<Vec<_>>(), "target": partes[1]}));
        }
    }
    (instalado, unioes)
}

/// Igual a host_union.plan: confere volumes e destino, sem montar nada.
pub(crate) async fn plano_uniao<H: Host>(h: &H, ramos: &[String], destino: &str, unioes: &[Value]) -> Result<Value, String> {
    let destino = destino_valido(destino)?;
    let mut erros: Vec<String> = Vec::new();
    let mut avisos: Vec<String> = Vec::new();
    let lista = h.volumes();
    let mut volumes: HashMap<String, Value> = HashMap::new();
    for v in &lista {
        volumes.insert(v["mount"].as_str().unwrap_or("").to_string(), v.clone());
    }
    let mut discos_pedidos: Vec<String> = Vec::new();
    for r in ramos {
        if let Some(v) = volumes.get(r) {
            discos_pedidos.extend(textos(&v["disks"]));
        }
    }
    let mut smart: HashMap<String, Value> = HashMap::new();
    for d in h.smart(&discos_pedidos).await {
        smart.insert(d["name"].as_str().unwrap_or("").to_string(), d);
    }
    let em_uniao: Vec<String> = unioes.iter().flat_map(|u| textos(&u["sources"])).collect();
    let discos_do_sistema: Vec<String> = volumes.get("/").map(|v| textos(&v["disks"])).unwrap_or_default();
    if ramos.len() < 2 {
        erros.push("Escolha pelo menos dois volumes para unir.".into());
    }
    if ramos.len() > MAX_RAMOS {
        erros.push(format!("No máximo {MAX_RAMOS} volumes por união."));
    }
    let mut vistos: Vec<(String, String)> = Vec::new();
    let mut linhas: Vec<Value> = Vec::new();
    for ponto in ramos {
        let Some(volume) = volumes.get(ponto) else {
            erros.push(format!("{ponto} não é um volume montado no servidor."));
            continue;
        };
        let fs = volume["fs"].as_str().unwrap_or("");
        let discos = textos(&volume["disks"]);
        if !FS_UNIAO.contains(&fs) {
            erros.push(format!("{ponto} usa {fs}, que o utilitário não une."));
        }
        if volume["read_only"].as_bool().unwrap_or(false) {
            erros.push(format!("{ponto} está somente leitura."));
        }
        if em_uniao.contains(ponto) {
            erros.push(format!("{ponto} já faz parte de outra união. Desfaça a união antes de usar o volume de novo."));
        }
        if discos.iter().any(|d| discos_do_sistema.contains(d)) {
            erros.push(format!("{ponto} está no disco do sistema. Esse disco nunca entra numa união."));
        }
        if !RAIZES_UNIAO.iter().any(|r| sob(ponto, r)) {
            erros.push(format!("{ponto} precisa estar em /srv ou /mnt."));
        }
        if sob(destino, ponto) || sob(ponto, destino) {
            erros.push(format!("{ponto} e o destino se sobrepõem."));
        }
        for d in &discos {
            if let Some((_, outro)) = vistos.iter().find(|(x, _)| x == d) {
                if outro != ponto {
                    erros.push(format!("{ponto} e {outro} estão no mesmo disco ({d})."));
                }
            } else {
                vistos.push((d.clone(), ponto.clone()));
            }
        }
        let smart_do_volume: Vec<&Value> = discos.iter().filter_map(|d| smart.get(d)).collect();
        for d in &smart_do_volume {
            if d["state"].as_str() != Some("ok") {
                continue;
            }
            let ruins: Vec<String> = ["reallocated", "pending", "uncorrectable"]
                .iter()
                .filter(|k| positivo(&d[**k]))
                .map(|k| format!("{k} {}", d[*k]))
                .collect();
            if !ruins.is_empty() || d["healthy"] == Value::Bool(false) {
                let texto = if ruins.is_empty() { "SMART reprovado".to_string() } else { ruins.join(", ") };
                avisos.push(format!(
                    "{} ({ponto}) tem sinais de falha: {texto}. Um disco que falha leva os arquivos dele junto.",
                    d["name"].as_str().unwrap_or("")
                ));
            }
        }
        let (total, usado, percent) = uso_do_volume(h, volume);
        let campo = |d: &Value, k: &str| d.get(k).cloned().unwrap_or(Value::Null);
        linhas.push(json!({
            "mount": ponto, "fs": fs, "disks": discos, "total_gb": total, "used_gb": usado, "percent": percent,
            "smart": smart_do_volume.iter().map(|d| json!({
                "name": campo(d, "name"), "state": campo(d, "state"), "healthy": campo(d, "healthy"),
                "reallocated": campo(d, "reallocated"), "pending": campo(d, "pending"),
                "uncorrectable": campo(d, "uncorrectable"), "temp_c": campo(d, "temp_c"),
            })).collect::<Vec<_>>(),
        }));
    }
    if volumes.contains_key(destino) {
        erros.push("O destino já é um ponto de montagem.".into());
    }
    if linhas.iter().any(|l| l["mount"].as_str() == Some(destino)) {
        erros.push("O destino não pode ser um dos volumes.".into());
    }
    if erros.is_empty() {
        avisos.insert(0, "Nada é formatado nem apagado. Os arquivos continuam em cada disco.".into());
        avisos.push("Sem redundância: se um disco falhar, só os arquivos que estavam nele se perdem. Tenha backup no Kopia antes.".into());
        avisos.push("Arquivos novos vão para o volume com mais espaço livre.".into());
    }
    Ok(json!({
        "target": destino,
        "branches": linhas,
        "warnings": avisos,
        "can_apply": erros.is_empty(),
        "errors": erros,
        "token": digest(ramos, destino),
        "command": format!("mount -t fuse.mergerfs -o {OPCOES_UNIAO} '{}' {destino}", ramos.join(":")),
    }))
}

// ---------- Corpo (os modelos Pydantic de app/api/host.py) ----------

fn booleano_obrigatorio(obj: &Map<String, Value>, campo: &str, erros: &mut Erros) -> Option<bool> {
    if !obj.contains_key(campo) {
        erros.push(validacao::erro("missing", vec![json!("body"), json!(campo)], "Field required", &Value::Object(obj.clone()), None));
        return None;
    }
    validacao::booleano(obj, &[json!("body")], campo, false, erros)
}

/// Lê os campos de texto obrigatórios, na ordem do modelo. Erro de formato vira o 422 do FastAPI.
fn campos(corpo: &Value, nomes: &[&str]) -> Result<Vec<String>, Resposta> {
    let obj = validacao::objeto(corpo).map_err(erro_422)?;
    let mut erros = Erros::new();
    let valores: Vec<Option<String>> =
        nomes.iter().map(|n| validacao::texto(obj, &[json!("body")], n, None, None, &mut erros)).collect();
    if !erros.is_empty() {
        return Err(erro_422(erros));
    }
    Ok(valores.into_iter().map(Option::unwrap_or_default).collect())
}

fn erro_422(erros: Erros) -> Resposta {
    let (s, v) = validacao::resposta(erros);
    (s, Some(v))
}

/// Corpo de UnionPlan e UnionMount: password (só no mount), branches, target e token (só no mount).
fn corpo_uniao(corpo: &Value, montar: bool) -> Result<(String, Vec<String>, String, String), Resposta> {
    let obj = validacao::objeto(corpo).map_err(erro_422)?;
    let pai = [json!("body")];
    let mut erros = Erros::new();
    let senha = if montar { validacao::texto(obj, &pai, "password", None, None, &mut erros) } else { Some(String::new()) };
    let ramos = validacao::lista(obj, &pai, "branches", usize::MAX, &mut erros, |v, loc, e| validacao::texto_solto(v, loc, e));
    let destino = validacao::texto(obj, &pai, "target", None, None, &mut erros);
    let token = if montar { validacao::texto(obj, &pai, "token", None, None, &mut erros) } else { Some(String::new()) };
    if !erros.is_empty() {
        return Err(erro_422(erros));
    }
    Ok((senha.unwrap_or_default(), ramos.unwrap_or_default(), destino.unwrap_or_default(), token.unwrap_or_default()))
}

// ---------- Rotas ----------

/// Rotas de escrita do host atendidas aqui (método, caminho).
pub const ROTAS: [(&str, &str); 16] = [
    ("PUT", "/api/host/hostname"),
    ("PUT", "/api/host/timezone"),
    ("POST", "/api/host/updates/check"),
    ("POST", "/api/host/updates/install"),
    ("PUT", "/api/host/updates/automatic"),
    ("POST", "/api/host/power"),
    ("POST", "/api/host/services/restart"),
    ("POST", "/api/host/docker/clean"),
    ("POST", "/api/host/cleanup/run"),
    ("POST", "/api/host/tuning/apply"),
    ("POST", "/api/host/orphans/delete"),
    ("POST", "/api/host/unify/apply"),
    ("POST", "/api/host/union/plan"),
    ("POST", "/api/host/union/mount"),
    ("POST", "/api/host/union/unmount"),
    // Fica na lista para o teste conferir que não é atendida aqui.
    ("POST", "/api/host/panel-update/install"),
];

/// Igual às rotas de app/api/host.py. `confere` é o _confirm_admin (senha do administrador, com o
/// bloqueio de tentativas): devolve o erro pronto quando recusa. A senha nunca vai para log nem resposta.
pub(crate) async fn atende<H: Host>(
    h: &H,
    metodo: &str,
    caminho: &str,
    corpo: &Value,
    ator: &str,
    confere: impl Fn(&str) -> Result<(), FalhaHost>,
) -> Resposta {
    macro_rules! tenta {
        ($e:expr) => {
            match $e {
                Ok(v) => v,
                Err(r) => return r,
            }
        };
    }
    macro_rules! senha {
        ($s:expr) => {
            if let Err((s, m)) = confere(&$s) {
                return detalhe(s, m);
            }
        };
    }
    match (metodo, caminho) {
        ("PUT", "/api/host/hostname") => {
            let c = tenta!(campos(corpo, &["hostname"]));
            let nome = strip_py(&c[0]).to_lowercase();
            let msg = format!("Nome do servidor alterado para {nome}.");
            let r = if nome_valido(&nome) {
                age(h, ator, &format!("nome do servidor: {nome}"), HOSTNAME_SCRIPT, std::slice::from_ref(&nome), 30).await
            } else {
                Err(Falha::Valor("Use de 1 a 63 letras minúsculas, números ou traço, sem começar nem terminar com traço.".into()))
            };
            acao(msg, r)
        }
        ("PUT", "/api/host/timezone") => {
            let c = tenta!(campos(corpo, &["timezone"]));
            let fuso = strip_py(&c[0]).to_string();
            let msg = format!("Fuso horário alterado para {fuso}.");
            let r = if fuso_valido(&fuso) {
                age(h, ator, &format!("fuso horário: {fuso}"), TIMEZONE_SCRIPT, std::slice::from_ref(&fuso), 30).await
            } else {
                Err(Falha::Valor("Fuso horário inválido. Exemplo: America/Sao_Paulo.".into()))
            };
            acao(msg, r)
        }
        ("POST", "/api/host/updates/check") => {
            acao("Lista de atualizações renovada.".into(), age(h, ator, "buscar atualizações", CHECK_SCRIPT, &[], 180).await)
        }
        ("POST", "/api/host/updates/install") => {
            let c = tenta!(campos(corpo, &["password"]));
            senha!(c[0]);
            let r = age(h, ator, "instalar atualizações", UNIT_SCRIPT, &[INSTALL_COMMAND.to_string()], 30).await;
            acao("Atualização iniciada.".into(), r)
        }
        ("PUT", "/api/host/updates/automatic") => {
            let obj = tenta!(validacao::objeto(corpo).map_err(erro_422));
            let mut erros = Erros::new();
            let s = validacao::texto(obj, &[json!("body")], "password", None, None, &mut erros);
            let ligar = booleano_obrigatorio(obj, "enabled", &mut erros);
            if !erros.is_empty() {
                return erro_422(erros);
            }
            senha!(s.unwrap_or_default());
            if ligar.unwrap_or(false) {
                let r = age(h, ator, "ligar atualizações automáticas", UNIT_SCRIPT, &[AUTO_ON_COMMAND.to_string()], 30).await;
                acao("Ligando as atualizações automáticas.".into(), r)
            } else {
                let r = age(h, ator, "desligar atualizações automáticas", AUTO_OFF_SCRIPT, &[], 30).await;
                acao("Atualizações automáticas desligadas.".into(), r)
            }
        }
        ("POST", "/api/host/power") => {
            let c = tenta!(campos(corpo, &["password", "action"]));
            senha!(c[0]);
            let reiniciar = c[1] == "restart";
            let msg = if reiniciar { "O servidor vai reiniciar em alguns segundos." } else { "O servidor vai desligar em alguns segundos." };
            let verbo = match c[1].as_str() {
                "restart" => "reboot",
                "shutdown" => "poweroff",
                _ => return acao(msg.into(), Err(Falha::Valor("Ação inválida.".into()))),
            };
            let titulo = if reiniciar { "reiniciar o servidor" } else { "desligar o servidor" };
            acao(msg.into(), age(h, ator, titulo, POWER_SCRIPT, &[verbo.to_string()], 30).await)
        }
        ("POST", "/api/host/services/restart") => {
            let c = tenta!(campos(corpo, &["password", "service"]));
            senha!(c[0]);
            let unidade = c[1].clone();
            let msg = format!("{unidade} reiniciado.");
            let saida = match h.roda(crate::host_servicos::SCRIPT_SERVICOS, &[], 30).await {
                Ok(s) => s,
                Err(f) => return acao(msg, Err(Falha::Host(f))),
            };
            // A lista traz os nomes reais: um apelido não serve para contornar a lista de protegidos.
            let pode = crate::host_servicos::servicos(&saida, crate::host_servicos::NAO_REINICIAR)
                .iter()
                .any(|s| s["name"].as_str() == Some(unidade.as_str()) && s["restartable"] == true);
            let r = if pode {
                age(h, ator, &format!("reiniciar o serviço {unidade}"), RESTART_SCRIPT, std::slice::from_ref(&unidade), 120).await
            } else {
                Err(Falha::Valor("Este serviço não pode ser reiniciado pelo painel.".into()))
            };
            acao(msg, r)
        }
        ("POST", "/api/host/docker/clean") => {
            let obj = tenta!(validacao::objeto(corpo).map_err(erro_422));
            let mut erros = Erros::new();
            let s = validacao::texto(obj, &[json!("body")], "password", None, None, &mut erros);
            let sem_uso = validacao::booleano(obj, &[json!("body")], "unused_images", false, &mut erros);
            if !erros.is_empty() {
                return erro_422(erros);
            }
            senha!(s.unwrap_or_default());
            match limpa_docker(h, ator, sem_uso.unwrap_or(false)).await {
                Ok(resumo) => feito(format!("Limpeza concluída: {resumo}.")),
                Err(f) => falha(f),
            }
        }
        ("POST", "/api/host/cleanup/run") => {
            let c = tenta!(campos(corpo, &["password", "item"]));
            senha!(c[0]);
            let item = c[1].as_str();
            let Some(titulo) = titulo_limpeza(item) else {
                return falha(Falha::Valor("Limpeza desconhecida.".into()));
            };
            let r = if item == "docker" {
                limpa_docker(h, ator, false).await
            } else {
                let script = script_limpeza(item).unwrap_or_default();
                registrado(h, ator, &format!("limpeza: {}", titulo.to_lowercase()), || async {
                    h.roda(&script, &[], 300).await.map(|s| format!("{} liberados", human_size(liberado(&s).max(0))))
                })
                .await
            };
            match r {
                Ok(resumo) => feito(format!("Limpeza concluída: {resumo}.")),
                Err(f) => falha(f),
            }
        }
        ("POST", "/api/host/tuning/apply") => {
            let c = tenta!(campos(corpo, &["password", "id"]));
            senha!(c[0]);
            let msg = "Ajuste aplicado. Confira o registro do servidor.".to_string();
            let Some((titulo, script, prazo)) = ajuste(&c[1]) else {
                return acao(msg, Err(Falha::Valor("Esta sugestão não pode ser aplicada pelo painel.".into())));
            };
            acao(msg, age(h, ator, &format!("ajuste do host: {titulo}"), &script, &[], prazo).await)
        }
        ("POST", "/api/host/orphans/delete") => {
            let c = tenta!(campos(corpo, &["password", "name"]));
            senha!(c[0]);
            let nome = c[1].clone();
            let msg = format!("Pasta {nome} apagada.");
            let saida = match h.roda(crate::host_tuning::SCRIPT_AJUSTE, &[], 120).await {
                Ok(s) => s,
                Err(f) => return acao(msg, Err(Falha::Host(f))),
            };
            let pastas: Vec<String> = crate::host_tuning::valores(&saida)
                .get("stacks")
                .map(|s| s.split_whitespace().map(String::from).collect())
                .unwrap_or_default();
            // Sem Docker, a lista de órfãs fica vazia (como no Python): nada é apagado.
            let orfas = match h.containers().await {
                Ok(cs) => crate::host_orfas::orfas(&pastas, cs.as_array().map(Vec::as_slice).unwrap_or(&[])),
                Err(_) => Vec::new(),
            };
            let r = if orfas.contains(&nome) {
                age(h, ator, &format!("apagar pasta órfã {nome} de /srv/stacks"), ORPHAN_DELETE_SCRIPT, std::slice::from_ref(&nome), 600).await
            } else {
                Err(Falha::Valor("Esta pasta não está na lista de órfãs. Atualize as sugestões e tente de novo.".into()))
            };
            acao(msg, r)
        }
        ("POST", "/api/host/unify/apply") => {
            let c = tenta!(campos(corpo, &["password", "path"]));
            senha!(c[0]);
            let caminho = c[1].clone();
            let msg = format!("Pasta {caminho} movida para /srv/stacks.");
            acao(msg, unifica(h, ator, &caminho).await)
        }
        ("POST", "/api/host/union/plan") => {
            let (_, ramos, destino, _) = tenta!(corpo_uniao(corpo, false));
            // O Python lê as uniões antes de validar; falha do host aqui não é tratada (500).
            let unioes = match h.roda(UNION_LIST_SCRIPT, &[], 30).await {
                Ok(s) => estado_unioes(&s).1,
                Err(_) => return INTERNO,
            };
            match plano_uniao(h, &ramos, &destino, &unioes).await {
                Ok(p) => (StatusCode::OK, Some(p)),
                Err(m) => detalhe(StatusCode::BAD_REQUEST, m),
            }
        }
        ("POST", "/api/host/union/mount") => {
            let (s, ramos, destino, token) = tenta!(corpo_uniao(corpo, true));
            senha!(s);
            let msg = format!("União criada em {destino}.");
            acao(msg, monta(h, ator, &ramos, &destino, &token).await)
        }
        ("POST", "/api/host/union/unmount") => {
            let c = tenta!(campos(corpo, &["password", "target"]));
            senha!(c[0]);
            let destino = c[1].clone();
            let msg = format!("União desfeita em {destino}.");
            let r = match destino_valido(&destino) {
                Err(m) => Err(Falha::Valor(m)),
                Ok(d) => registrado(h, ator, "desfazer união", || async {
                    h.roda(UNION_UNMOUNT_SCRIPT, &[d.to_string()], 60)
                        .await
                        .map(|s| if strip_py(&s).is_empty() { String::new() } else { d.to_string() })
                })
                .await
                .map(|_| ()),
            };
            acao(msg, r)
        }
        _ => detalhe(StatusCode::NOT_FOUND, "Not Found"),
    }
}

/// Igual a host_admin.clean_docker: poda imagens (sem nome, ou também as sem uso) e o cache de build.
async fn limpa_docker<H: Host>(h: &H, ator: &str, sem_uso: bool) -> Result<String, Falha> {
    let titulo = if sem_uso { "limpar cache e imagens sem uso do Docker" } else { "limpar cache e imagens sem nome do Docker" };
    registrado(h, ator, titulo, || async {
        let erro = || (StatusCode::BAD_GATEWAY, "A limpeza do Docker falhou ou ficou pela metade. Veja os logs do verticelab-ui.".to_string());
        let mut liberado = h.poda_imagens(!sem_uso).await.map_err(|_| erro())?;
        liberado += h.poda_build().await.map_err(|_| erro())?;
        Ok(format!("{} liberados", human_size(liberado)))
    })
    .await
}

/// Igual a host_storage.unify_apply: move só o que a pré-visualização mostra e nunca pasta em uso.
async fn unifica<H: Host>(h: &H, ator: &str, caminho: &str) -> Result<(), Falha> {
    // Sem Docker, o Python não trata a exceção: 500.
    let containers = h.containers().await.map_err(|_| Falha::Interna)?;
    let lista = containers.as_array().cloned().unwrap_or_default();
    let raizes = crate::unificacao::raizes(&lista);
    let dispositivos = h.roda(crate::host_storage::SCRIPT_DISPOSITIVOS, &raizes, 120).await?;
    let plano = crate::unificacao::plano(&lista, &dispositivos);
    let item = plano["items"].as_array().and_then(|i| i.iter().find(|i| i["path"].as_str() == Some(caminho)).cloned());
    let Some(item) = item else {
        return Err(Falha::Valor("Esta pasta não está na pré-visualização. Atualize e tente de novo.".into()));
    };
    if item["busy"] == true {
        return Err(Falha::Valor("Um container está rodando com esta pasta. Pare o app antes de mover.".into()));
    }
    let destino = item["target"].as_str().unwrap_or("").to_string();
    age(h, ator, &format!("mover {caminho} para {destino}"), MOVE_SCRIPT, &[caminho.to_string(), destino], 3600).await
}

/// Igual a host_union.mount: confere o plano de novo e o token antes de montar.
async fn monta<H: Host>(h: &H, ator: &str, ramos: &[String], destino: &str, token: &str) -> Result<(), Falha> {
    let unioes = estado_unioes(&h.roda(UNION_LIST_SCRIPT, &[], 30).await?).1;
    let plano = plano_uniao(h, ramos, destino, &unioes).await.map_err(Falha::Valor)?;
    if plano["can_apply"] != true {
        let primeiro = plano["errors"][0].as_str().unwrap_or("").to_string();
        return Err(Falha::Host((StatusCode::BAD_REQUEST, primeiro)));
    }
    if plano["token"].as_str() != Some(token) {
        return Err(Falha::Host((StatusCode::CONFLICT, "O plano mudou desde a conferência. Confira de novo.".into())));
    }
    let resumo = format!("{destino} com {}", ramos.join(", "));
    let mut args = vec![destino.to_string()];
    args.extend(ramos.iter().cloned());
    registrado(h, ator, "unir volumes", || async {
        h.roda(UNION_MOUNT_SCRIPT, &args, 60).await.map(|s| if strip_py(&s).is_empty() { String::new() } else { resumo.clone() })
    })
    .await
    .map(|_| ())
}

// ---------- Auditoria (o mesmo arquivo do Python) ----------

/// Linha do host-audit.jsonl como json.dumps(entry, ensure_ascii=False) do Python.
pub fn linha_auditoria(em: &str, ator: &str, acao: &str, status: &str) -> String {
    let t = |s: &str| serde_json::to_string(s).unwrap_or_default();
    format!("{{\"at\": {}, \"actor\": {}, \"action\": {}, \"status\": {}}}", t(em), t(ator), t(acao), t(status))
}

fn pasta_de_dados() -> std::path::PathBuf {
    std::path::PathBuf::from(crate::env_or("VERTICELAB_DATA_DIR", "/var/lib/verticelab"))
}

/// Igual a host_admin.record com o gancho do main.py (_log_host_action): grava o registro e,
/// fora do "pedido", uma linha "servidor" no histórico de atividades. Disco cheio não para a ação.
pub fn registra_no_disco(dir: &std::path::Path, ator: &str, acao: &str, status: &str) {
    use std::io::Write;
    let em = chrono::Utc::now().format("%Y-%m-%dT%H:%M:%SZ").to_string();
    let linha = linha_auditoria(&em, ator, acao, status);
    let gravou = std::fs::create_dir_all(dir).and_then(|_| {
        let mut f = std::fs::OpenOptions::new().create(true).append(true).open(dir.join("host-audit.jsonl"))?;
        f.write_all(format!("{linha}\n").as_bytes())
    });
    if let Err(e) = gravou {
        eprintln!("[host] registro não gravado ({e}): {linha}");
    }
    if status != "pedido" {
        if let Err(e) = crate::historico_atividade::registra(dir, "servidor", &format!("{acao}: {status} ({ator})")) {
            eprintln!("[historico] não gravou servidor: {e}");
        }
    }
}

// ---------- O host real ----------

/// Uma ação por vez neste processo, como o _LOCK do Python.
static TRAVA: std::sync::OnceLock<std::sync::Arc<tokio::sync::Mutex<()>>> = std::sync::OnceLock::new();

/// Trava entre processos (flock no host-acao.lock): o Python usa o mesmo arquivo, então Rust e
/// Python não rodam duas ações no servidor ao mesmo tempo enquanto convivem.
struct TravaDeArquivo(#[allow(dead_code)] std::fs::File);

fn trava_de_arquivo(dir: &std::path::Path) -> Option<Option<TravaDeArquivo>> {
    use std::os::unix::io::AsRawFd;
    let Ok(f) = std::fs::create_dir_all(dir).and_then(|_| {
        std::fs::OpenOptions::new().create(true).truncate(false).write(true).open(dir.join("host-acao.lock"))
    }) else {
        // Sem como abrir o arquivo (disco cheio): vale só a trava do processo, como antes.
        return Some(None);
    };
    // SAFETY: flock no descritor aberto acima; a trava sai quando o arquivo fecha.
    let r = unsafe { libc::flock(f.as_raw_fd(), libc::LOCK_EX | libc::LOCK_NB) };
    if r == 0 {
        Some(Some(TravaDeArquivo(f)))
    } else {
        None
    }
}

pub(crate) struct HostReal;

impl Host for HostReal {
    async fn roda(&self, script: &str, args: &[String], prazo_s: u64) -> Result<String, FalhaHost> {
        crate::roda_no_host_prazo(script, args, prazo_s).await
    }

    async fn containers(&self) -> Result<Value, String> {
        crate::host_servicos::containers_docker().await
    }

    async fn poda_imagens(&self, dangling: bool) -> Result<i64, String> {
        // filters={"dangling":["true"|"false"]}, como o SDK do Python codifica.
        let filtro = if dangling { "%7B%22dangling%22%3A%5B%22true%22%5D%7D" } else { "%7B%22dangling%22%3A%5B%22false%22%5D%7D" };
        poda(&format!("/images/prune?filters={filtro}")).await
    }

    async fn poda_build(&self) -> Result<i64, String> {
        poda("/build/prune?all=True").await
    }

    fn volumes(&self) -> Vec<Value> {
        let proc = std::path::PathBuf::from(crate::env_or("HOST_PROC", "/proc"));
        let mountinfo = std::fs::read_to_string(proc.join("1/mountinfo")).unwrap_or_default();
        crate::discos_host::host_volumes(&mountinfo, std::path::Path::new("/sys"))
    }

    async fn smart(&self, discos: &[String]) -> Vec<Value> {
        let Ok(docker) = crate::docker::connect() else {
            return Vec::new();
        };
        let mut lidos = Vec::new();
        for disco in crate::discos_host::physical_disks(std::path::Path::new("/sys")) {
            if discos.iter().any(|d| disco["device"].as_str() == Some(d.as_str())) {
                lidos.push(crate::auxiliar_host::le_disco_smart(&docker, &disco).await);
            }
        }
        lidos
    }

    fn uso(&self, ponto: &str) -> Option<(u64, u64)> {
        let c = std::ffi::CString::new(ponto).ok()?;
        let mut st: libc::statvfs = unsafe { std::mem::zeroed() };
        // SAFETY: caminho terminado em zero e estrutura do tamanho certo.
        if unsafe { libc::statvfs(c.as_ptr(), &mut st) } != 0 {
            return None;
        }
        // Igual a shutil.disk_usage: total = blocks * frsize, usado = (blocks - bfree) * frsize.
        let bloco = st.f_frsize as u64;
        let total = st.f_blocks as u64 * bloco;
        Some((total, total - st.f_bfree as u64 * bloco))
    }

    fn trava(&self) -> Option<Box<dyn Send>> {
        let mutex = TRAVA.get_or_init(|| std::sync::Arc::new(tokio::sync::Mutex::new(()))).clone();
        let guarda = mutex.try_lock_owned().ok()?;
        let arquivo = trava_de_arquivo(&pasta_de_dados())?;
        Some(Box::new((guarda, arquivo)))
    }

    fn registra(&self, ator: &str, acao: &str, status: &str) {
        registra_no_disco(&pasta_de_dados(), ator, acao, status);
    }
}

/// POST de poda pelo socket do Docker; devolve SpaceReclaimed. Prazo de 600 s, como o Python.
async fn poda(caminho: &str) -> Result<i64, String> {
    use tokio::io::{AsyncReadExt, AsyncWriteExt};
    let pedido = async {
        let mut socket =
            tokio::net::UnixStream::connect(crate::host_servicos::caminho_socket()).await.map_err(|e| format!("socket: {e}"))?;
        let texto = format!("POST {caminho} HTTP/1.0\r\nHost: docker\r\nContent-Length: 0\r\n\r\n");
        socket.write_all(texto.as_bytes()).await.map_err(|e| format!("envio: {e}"))?;
        let mut bruto = Vec::new();
        socket.read_to_end(&mut bruto).await.map_err(|e| format!("leitura: {e}"))?;
        crate::host_servicos::corpo_http(&bruto)
    };
    let corpo = tokio::time::timeout(std::time::Duration::from_secs(600), pedido).await.map_err(|_| "prazo".to_string())??;
    let v: Value = serde_json::from_slice(&corpo).map_err(|e| format!("json: {e}"))?;
    Ok(v["SpaceReclaimed"].as_i64().unwrap_or(0))
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::cell::RefCell;

    const FIXTURE: &str = include_str!("../../tests/fixtures/host_escritas_casos.json");

    struct Falso {
        respostas: RefCell<Vec<Value>>,
        docker: Value,
        volumes: Vec<Value>,
        smart: Vec<Value>,
        usos: HashMap<String, (u64, u64)>,
        chamadas: RefCell<Vec<(String, Vec<String>, u64)>>,
        podas: RefCell<Vec<Value>>,
        auditoria: RefCell<Vec<Vec<String>>>,
        ocupado: bool,
    }

    impl Host for Falso {
        async fn roda(&self, script: &str, args: &[String], prazo_s: u64) -> Result<String, FalhaHost> {
            self.chamadas.borrow_mut().push((script.to_string(), args.to_vec(), prazo_s));
            let r = if self.respostas.borrow().is_empty() { json!({"code": 0, "stdout": "", "stderr": ""}) } else { self.respostas.borrow_mut().remove(0) };
            // Mesmo mapeamento de roda_no_host_prazo (e de host_admin._on_host).
            match r.as_str() {
                Some("timeout") => return Err((StatusCode::BAD_GATEWAY, "O servidor não respondeu a tempo.".into())),
                Some("docker") => {
                    return Err((StatusCode::BAD_GATEWAY, "Não foi possível acessar o servidor pelo Docker. Veja os logs do verticelab-ui.".into()))
                }
                _ => {}
            }
            let codigo = r["code"].as_i64().unwrap();
            if codigo == 0 {
                return Ok(r["stdout"].as_str().unwrap().to_string());
            }
            let ultima = r["stderr"].as_str().unwrap().trim().lines().last().unwrap_or("").to_string();
            let msg = if ultima.is_empty() { format!("O comando terminou com código {codigo}.") } else { ultima };
            let status = match codigo {
                64 => StatusCode::BAD_REQUEST,
                75 => StatusCode::CONFLICT,
                _ => StatusCode::BAD_GATEWAY,
            };
            Err((status, msg))
        }
        async fn containers(&self) -> Result<Value, String> {
            if self.docker["erro"] == true {
                return Err("falso".into());
            }
            Ok(self.docker.get("containers").cloned().unwrap_or(json!([])))
        }
        async fn poda_imagens(&self, dangling: bool) -> Result<i64, String> {
            self.podas.borrow_mut().push(json!({"tipo": "imagens", "dangling": dangling}));
            if self.docker["erro_poda"] == true {
                return Err("falso".into());
            }
            Ok(self.docker["imagens"].as_i64().unwrap_or(0))
        }
        async fn poda_build(&self) -> Result<i64, String> {
            self.podas.borrow_mut().push(json!({"tipo": "build", "all": true}));
            Ok(self.docker["build"].as_i64().unwrap_or(0))
        }
        fn volumes(&self) -> Vec<Value> {
            self.volumes.clone()
        }
        async fn smart(&self, _discos: &[String]) -> Vec<Value> {
            self.smart.clone()
        }
        fn uso(&self, ponto: &str) -> Option<(u64, u64)> {
            self.usos.get(ponto).copied()
        }
        fn trava(&self) -> Option<Box<dyn Send>> {
            if self.ocupado {
                None
            } else {
                Some(Box::new(()))
            }
        }
        fn registra(&self, ator: &str, acao: &str, status: &str) {
            self.auditoria.borrow_mut().push(vec![ator.into(), acao.into(), status.into()]);
        }
    }

    fn falso(fixture: &Value, caso: &Value) -> Falso {
        Falso {
            respostas: RefCell::new(caso["host"].as_array().unwrap().clone()),
            docker: caso["docker"].clone(),
            volumes: fixture["volumes"].as_array().unwrap().clone(),
            smart: fixture["smart"].as_array().unwrap().clone(),
            usos: fixture["usos"]
                .as_object()
                .unwrap()
                .iter()
                .map(|(k, v)| (k.clone(), (v[0].as_u64().unwrap(), v[1].as_u64().unwrap())))
                .collect(),
            chamadas: RefCell::new(Vec::new()),
            podas: RefCell::new(Vec::new()),
            auditoria: RefCell::new(Vec::new()),
            ocupado: false,
        }
    }

    fn confere_de(senha: String) -> impl Fn(&str) -> Result<(), FalhaHost> {
        move |s: &str| if s == senha { Ok(()) } else { Err((StatusCode::FORBIDDEN, "Senha incorreta.".into())) }
    }

    fn roda<F: std::future::Future>(f: F) -> F::Output {
        tokio::runtime::Builder::new_current_thread().enable_all().build().unwrap().block_on(f)
    }

    #[test]
    fn scripts_iguais_aos_do_python() {
        let fixture: Value = serde_json::from_str(FIXTURE).unwrap();
        let s = &fixture["scripts"];
        let pares: Vec<(&str, String)> = vec![
            ("HOSTNAME", HOSTNAME_SCRIPT.into()),
            ("CHECK", CHECK_SCRIPT.into()),
            ("UNIT", UNIT_SCRIPT.into()),
            ("INSTALL_COMMAND", INSTALL_COMMAND.into()),
            ("AUTO_ON_COMMAND", AUTO_ON_COMMAND.into()),
            ("AUTO_OFF", AUTO_OFF_SCRIPT.into()),
            ("TIMEZONE", TIMEZONE_SCRIPT.into()),
            ("POWER", POWER_SCRIPT.into()),
            ("SERVICES", crate::host_servicos::SCRIPT_SERVICOS.into()),
            ("RESTART", RESTART_SCRIPT.into()),
            ("RUN_journal", script_limpeza("journal").unwrap()),
            ("RUN_apt", script_limpeza("apt").unwrap()),
            ("RUN_tmp", script_limpeza("tmp").unwrap()),
            ("TUNING", crate::host_tuning::SCRIPT_AJUSTE.into()),
            ("TUNING_journal", ajuste("journal").unwrap().1),
            ("TUNING_apt-cache", ajuste("apt-cache").unwrap().1),
            ("TUNING_autoremove", ajuste("autoremove").unwrap().1),
            ("ORPHAN_DELETE", ORPHAN_DELETE_SCRIPT.into()),
            ("DEVICE", crate::host_storage::SCRIPT_DISPOSITIVOS.into()),
            ("MOVE", MOVE_SCRIPT.into()),
            ("UNION_LIST", UNION_LIST_SCRIPT.into()),
            ("UNION_MOUNT", UNION_MOUNT_SCRIPT.into()),
            ("UNION_UNMOUNT", UNION_UNMOUNT_SCRIPT.into()),
        ];
        assert_eq!(pares.len(), s.as_object().unwrap().len(), "script novo no Python sem par no Rust");
        for (nome, texto) in pares {
            assert_eq!(s[nome].as_str().unwrap(), texto, "script {nome}");
        }
    }

    #[test]
    fn rotas_de_escrita_batem_com_as_do_python() {
        let fixture: Value = serde_json::from_str(FIXTURE).unwrap();
        let scripts = fixture["scripts"].as_object().unwrap();
        let senha = fixture["senha"].as_str().unwrap().to_string();
        let ator = fixture["ator"].as_str().unwrap();
        for caso in fixture["casos"].as_array().unwrap() {
            let nome = caso["nome"].as_str().unwrap();
            let h = falso(&fixture, caso);
            let corpo = caso.get("corpo").cloned().unwrap_or(Value::Null);
            let (status, resposta) = roda(atende(
                &h,
                caso["metodo"].as_str().unwrap(),
                caso["caminho"].as_str().unwrap(),
                &corpo,
                ator,
                confere_de(senha.clone()),
            ));
            let e = &caso["esperado"];
            assert_eq!(status.as_u16() as u64, e["status"].as_u64().unwrap(), "{nome}: status");
            match resposta {
                Some(v) => assert_eq!(v, e["corpo"], "{nome}: corpo"),
                None => assert_eq!(e["corpo"], "Internal Server Error", "{nome}: corpo"),
            }
            let chamadas: Vec<Value> = h
                .chamadas
                .borrow()
                .iter()
                .map(|(script, args, prazo)| {
                    let nome_script = scripts.iter().find(|(_, t)| t.as_str() == Some(script.as_str())).map(|(n, _)| n.clone());
                    json!({"script": nome_script.unwrap_or_else(|| script.clone()), "args": args, "timeout": prazo})
                })
                .collect();
            assert_eq!(Value::Array(chamadas), e["chamadas"], "{nome}: comandos no host");
            assert_eq!(Value::Array(h.podas.borrow().clone()), e["podas"], "{nome}: podas do Docker");
            assert_eq!(json!(*h.auditoria.borrow()), e["auditoria"], "{nome}: auditoria");
        }
    }

    #[test]
    fn acao_ocupada_devolve_409_sem_registro() {
        let fixture: Value = serde_json::from_str(FIXTURE).unwrap();
        let caso = json!({"host": [], "docker": {}});
        let mut h = falso(&fixture, &caso);
        h.ocupado = true;
        let (status, corpo) = roda(atende(&h, "POST", "/api/host/updates/check", &Value::Null, "admin", confere_de("x".into())));
        assert_eq!(status, StatusCode::CONFLICT);
        assert_eq!(corpo.unwrap()["detail"], "Outra ação no servidor está em andamento.");
        assert!(h.chamadas.borrow().is_empty() && h.auditoria.borrow().is_empty());
    }

    #[test]
    fn senha_recusada_nao_toca_o_host_nem_aparece_na_resposta() {
        let fixture: Value = serde_json::from_str(FIXTURE).unwrap();
        let caso = json!({"host": [], "docker": {}});
        let h = falso(&fixture, &caso);
        let corpo = json!({"password": "segredo-que-nao-pode-vazar", "action": "restart"});
        let (status, r) = roda(atende(&h, "POST", "/api/host/power", &corpo, "admin", confere_de("outra".into())));
        assert_eq!(status, StatusCode::FORBIDDEN);
        assert!(!r.unwrap().to_string().contains("segredo-que-nao-pode-vazar"));
        assert!(h.chamadas.borrow().is_empty() && h.auditoria.borrow().is_empty());
    }

    #[test]
    fn atualizador_do_painel_nao_e_atendido_aqui() {
        let fixture: Value = serde_json::from_str(FIXTURE).unwrap();
        let caso = json!({"host": [], "docker": {}});
        let h = falso(&fixture, &caso);
        let corpo = json!({"password": "x", "tag": "v1"});
        let (status, _) = roda(atende(&h, "POST", "/api/host/panel-update/install", &corpo, "admin", confere_de("x".into())));
        assert_eq!(status, StatusCode::NOT_FOUND);
        assert!(h.chamadas.borrow().is_empty());
    }

    #[test]
    fn linha_de_auditoria_no_formato_do_python() {
        let fixture: Value = serde_json::from_str(FIXTURE).unwrap();
        let linha = fixture["linha_auditoria"].as_str().unwrap();
        let em: Value = serde_json::from_str::<Value>(linha).unwrap()["at"].clone();
        assert_eq!(linha_auditoria(em.as_str().unwrap(), "ação \"com\" aspas", "linha\nnova ☃", "aceito"), linha);
    }

    #[test]
    fn auditoria_grava_arquivo_e_historico() {
        let dir = std::env::temp_dir().join(format!("vl-host-escritas-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        registra_no_disco(&dir, "admin", "buscar atualizações", "pedido");
        registra_no_disco(&dir, "admin", "buscar atualizações", "aceito");
        let texto = std::fs::read_to_string(dir.join("host-audit.jsonl")).unwrap();
        let linhas: Vec<Value> = texto.lines().map(|l| serde_json::from_str(l).unwrap()).collect();
        assert_eq!(linhas.len(), 2);
        assert_eq!(linhas[1]["status"], "aceito");
        let db = rusqlite::Connection::open(dir.join("history.db")).unwrap();
        let n: i64 = db
            .query_row("SELECT COUNT(*) FROM activity WHERE detail = 'buscar atualizações: aceito (admin)'", [], |r| r.get(0))
            .unwrap();
        assert_eq!(n, 1, "só o resultado entra no histórico, o pedido não");
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn trava_de_arquivo_recusa_a_segunda() {
        let dir = std::env::temp_dir().join(format!("vl-host-trava-{}", std::process::id()));
        let primeira = trava_de_arquivo(&dir).expect("primeira trava");
        assert!(primeira.is_some());
        assert!(trava_de_arquivo(&dir).is_none(), "segunda trava no mesmo arquivo tem de falhar");
        drop(primeira);
        assert!(trava_de_arquivo(&dir).is_some());
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn tamanhos_iguais_ao_human_size_do_python() {
        // Valores de host_admin.human_size no Python.
        for (bytes, esperado) in [
            (0, "0 B"), (999, "999 B"), (1000, "1 KB"), (1500, "2 KB"), (2500, "2 KB"), (999_499, "999 KB"),
            (999_500, "1000 KB"), (1_000_000, "1 MB"), (252_000_000, "252 MB"), (1_000_000_000, "1,0 GB"),
            (1_250_000_000, "1,2 GB"), (1_350_000_000, "1,4 GB"), (123_456_789_012, "123,5 GB"),
        ] {
            assert_eq!(human_size(bytes), esperado, "{bytes}");
        }
    }
}
