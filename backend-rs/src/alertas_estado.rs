//! Estado dos alertas e o laço de avaliação, iguais a app/alerts.py (Tracker) e ao banco de app/history.py.
//! Usa o mesmo arquivo SQLite (tabela alerts): um lado pode assumir do outro sem reenviar aviso aberto.
//! tests/fixtures/laco_alertas_casos.json vem de tests/gerar_laco_alertas.py (o Tracker do Python rodando de verdade).

use crate::alertas;
use rusqlite::{params, Connection, OptionalExtension};
use serde_json::{json, Value};
use std::{collections::BTreeMap, collections::HashMap, path::Path};

const HOUR: f64 = 3600.0;
/// Tabelas do SMART de app/history.py (o histórico que o alerta de disco lê).
pub const SCHEMA_SMART: &str = "
CREATE TABLE IF NOT EXISTS smart_last (disk TEXT PRIMARY KEY, reading TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS smart_log (
    ts INTEGER NOT NULL,
    disk TEXT NOT NULL,
    text TEXT NOT NULL,
    worse INTEGER NOT NULL
);
";

/// Mesmo trecho do _SCHEMA de app/history.py que cuida dos alertas.
pub const SCHEMA_ALERTAS: &str = "
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    key TEXT NOT NULL,
    kind TEXT NOT NULL,
    app TEXT NOT NULL,
    text TEXT NOT NULL,
    started INTEGER NOT NULL,
    ended INTEGER,
    notified INTEGER,
    hidden INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS alerts_key ON alerts (key, notified);
";

#[derive(Clone, Debug, PartialEq)]
pub struct Cond {
    pub key: String,
    pub kind: String,
    pub app: String,
    pub text: String,
}

impl Cond {
    pub fn from_value(v: &Value) -> Cond {
        let s = |k: &str| v[k].as_str().unwrap_or("").to_string();
        Cond { key: s("key"), kind: s("kind"), app: s("app"), text: s("text") }
    }
}

fn tem_erro(v: &Value) -> bool {
    match v {
        Value::Null => false,
        Value::String(s) => !s.is_empty(),
        Value::Bool(b) => *b,
        _ => true,
    }
}

fn ativo(v: &Value) -> bool {
    match v {
        Value::Bool(b) => *b,
        Value::Number(n) => n.as_f64().map_or(false, |x| x != 0.0),
        _ => false,
    }
}

fn lista<'a>(v: &'a Value) -> &'a [Value] {
    v.as_array().map(Vec::as_slice).unwrap_or(&[])
}

/// Junta as fontes de uma leitura, igual a alerts.compose do Python.
/// Devolve (condições, tipos não lidos na ordem do Python, se gravou o SMART).
pub fn compoe(
    store: &Store,
    entrada: &Value,
    alertas_backup: &[Value],
    now: f64,
    fresh: bool,
) -> rusqlite::Result<(Vec<Cond>, Vec<&'static str>, bool)> {
    let cfg = &entrada["configuracao"];
    let mut nao_lidos: Vec<&'static str> = Vec::new();
    let m = &entrada["metricas"];
    if ativo(&m["disks_loading"]) || ativo(&m["disks_error"]) {
        nao_lidos.push("disk");
    }
    if m["sampled_at"].is_null() {
        nao_lidos.push("temp");
    }
    let mut achados = alertas::host_conditions(m, lista(&entrada["volumes"]), &cfg["limits"]);
    let contentores = &entrada["containers"];
    if tem_erro(&contentores["error"]) {
        nao_lidos.push("app");
    }
    let pausados: Vec<&str> = lista(&entrada["pausados"]).iter().filter_map(Value::as_str).collect();
    let apps: Vec<Value> = alertas::app_conditions(lista(&contentores["containers"]))
        .into_iter()
        .filter(|a| !pausados.contains(&a["app"].as_str().unwrap_or("")))
        .collect();
    let rotas = &entrada["rotas"];
    if tem_erro(&rotas["error"]) {
        nao_lidos.push("service");
    }
    let mut quebrados: Vec<String> = apps.iter().filter_map(|a| a["app"].as_str().map(String::from)).collect();
    quebrados.extend(pausados.iter().map(|p| p.to_string()));
    achados.extend(apps);
    achados.extend(alertas::service_conditions(lista(&rotas["routes"]), &quebrados));
    achados.extend(alertas_backup.iter().cloned());
    let discos = lista(&entrada["smart"]);
    let salvou = if fresh { store.smart_save(discos, now)? } else { true };
    achados.extend(alertas::smart_conditions(discos, &store.smart_log()?, now));
    if !alertas::smart_readable(discos) {
        nao_lidos.push("smart");
    }
    let conds = achados
        .iter()
        .filter(|c| ativo(&cfg["enabled"][c["kind"].as_str().unwrap_or("")]))
        .filter(|c| !alertas::is_muted(&cfg["muted"], c["app"].as_str().unwrap_or(""), now))
        .map(Cond::from_value)
        .collect();
    Ok((conds, nao_lidos, salvou))
}

/// Tabela de atividade de app/history.py (_SCHEMA "activity").
const SCHEMA_ATIVIDADE: &str = "CREATE TABLE IF NOT EXISTS activity (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts INTEGER NOT NULL,
    action TEXT NOT NULL,
    detail TEXT NOT NULL
);";

/// Limites de app/history.py: atividade 90 dias e 5000 linhas.
pub const ATIVIDADE_DIAS: i64 = 90;
pub const ATIVIDADE_MAX: i64 = 5000;

pub struct Store {
    conn: Connection,
}

impl Store {
    /// Abre o banco. Arquivo ilegível (quick_check falhou ou o SQLite não abre) vira
    /// history.corrompido e o banco recomeça, como em history.History.__init__.
    pub fn open(path: &Path) -> rusqlite::Result<Store> {
        match Store::abre(path) {
            Ok(store) => Ok(store),
            Err(_) => {
                let _ = std::fs::rename(path, path.with_extension("corrompido"));
                for extra in ["-wal", "-shm"] {
                    let mut nome = path.as_os_str().to_owned();
                    nome.push(extra);
                    let _ = std::fs::remove_file(nome);
                }
                Store::abre(path)
            }
        }
    }

    fn abre(path: &Path) -> rusqlite::Result<Store> {
        let conn = Connection::open(path)?;
        let ok: String = conn.query_row("PRAGMA quick_check", [], |r| r.get(0))?;
        if ok != "ok" {
            return Err(rusqlite::Error::InvalidQuery);
        }
        Store::prepare(conn)
    }

    pub fn open_memory() -> rusqlite::Result<Store> {
        Store::prepare(Connection::open_in_memory()?)
    }

    fn prepare(conn: Connection) -> rusqlite::Result<Store> {
        // Mesmos PRAGMAs do Python: WAL para os dois lados conviverem no mesmo arquivo.
        conn.execute_batch("PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;")?;
        conn.execute_batch(SCHEMA_ALERTAS)?;
        conn.execute_batch(SCHEMA_SMART)?;
        conn.execute_batch(SCHEMA_ATIVIDADE)?;
        Ok(Store { conn })
    }

    /// Grava uma linha de atividade (history.add_activity). now em segundos Unix.
    pub fn add_activity(&self, action: &str, detail: &str, now: i64) -> rusqlite::Result<()> {
        self.conn.execute("INSERT INTO activity (ts, action, detail) VALUES (?1, ?2, ?3)", params![now, action, detail])?;
        Ok(())
    }

    /// Atividade do mais novo para o mais antigo (history.activity). before é o id já recebido;
    /// limit 0 traz todos; search é texto literal em action + detail, sem diferenciar maiúsculas.
    pub fn activity(&self, limit: i64, before: Option<i64>, search: &str, action: &str, hide: &[String]) -> rusqlite::Result<Vec<Value>> {
        let mut onde: Vec<String> = vec!["1".into()];
        let mut args: Vec<rusqlite::types::Value> = Vec::new();
        if let Some(b) = before.filter(|b| *b != 0) {
            onde.push("id < ?".into());
            args.push(b.into());
        }
        if !search.is_empty() {
            onde.push("instr(lower(action || ' ' || detail), lower(?)) > 0".into());
            args.push(search.to_string().into());
        }
        if !action.is_empty() {
            onde.push("action = ?".into());
            args.push(action.to_string().into());
        }
        if !hide.is_empty() {
            let marcas = vec!["?"; hide.len()].join(",");
            onde.push(format!("action NOT IN ({marcas})"));
            args.extend(hide.iter().map(|h| rusqlite::types::Value::from(h.clone())));
        }
        args.push(if limit == 0 { -1 } else { limit }.into());
        let sql = format!("SELECT id, ts, action, detail FROM activity WHERE {} ORDER BY id DESC LIMIT ?", onde.join(" AND "));
        let mut q = self.conn.prepare(&sql)?;
        let linhas = q.query_map(rusqlite::params_from_iter(args.iter()), |r| {
            let ts: i64 = r.get(1)?;
            Ok(json!({
                "id": r.get::<_, i64>(0)?,
                "time": crate::rotas_host::iso(ts),
                "action": r.get::<_, String>(2)?,
                "detail": r.get::<_, String>(3)?,
            }))
        })?;
        linhas.collect()
    }

    /// Limpeza por idade e quantidade (parte de history.prune sobre a atividade).
    pub fn prune_activity(&self, now: i64) -> rusqlite::Result<()> {
        self.conn.execute(
            "DELETE FROM activity WHERE ts < ?1 OR id <= (SELECT max(id) FROM activity) - ?2",
            params![now - ATIVIDADE_DIAS * 86400, ATIVIDADE_MAX],
        )?;
        Ok(())
    }

    /// Última leitura do SMART de um disco, como a gravou o Python (None se nunca leu).
    pub fn smart_last(&self, disk: &str) -> rusqlite::Result<Option<Value>> {
        let texto: Option<String> = self
            .conn
            .query_row("SELECT reading FROM smart_last WHERE disk = ?1", params![disk], |r| r.get(0))
            .optional()?;
        Ok(texto.and_then(|t| serde_json::from_str(&t).ok()))
    }

    /// Leitura e mudança juntas, como history.save_smart: a mudança só entra se houver texto.
    pub fn save_smart(&self, disk: &str, reading: &Value, change: &str, worse: bool, now: f64) -> rusqlite::Result<()> {
        let tx = self.conn.unchecked_transaction()?;
        if !change.is_empty() {
            tx.execute(
                "INSERT INTO smart_log VALUES (?1, ?2, ?3, ?4)",
                params![now as i64, disk, change, worse as i64],
            )?;
        }
        tx.execute(
            "INSERT INTO smart_last VALUES (?1, ?2) ON CONFLICT (disk) DO UPDATE SET reading = excluded.reading",
            params![disk, reading.to_string()],
        )?;
        tx.commit()
    }

    /// Mudanças do SMART, da mais nova para a mais antiga, como history.smart_log (até 200).
    pub fn smart_log(&self) -> rusqlite::Result<Vec<Value>> {
        let mut q = self.conn.prepare(
            "SELECT ts, disk, text, worse FROM smart_log ORDER BY ts DESC, rowid DESC LIMIT 200",
        )?;
        let rows = q.query_map([], |r| {
            Ok(serde_json::json!({
                "ts": r.get::<_, i64>(0)?,
                "disk": r.get::<_, String>(1)?,
                "text": r.get::<_, String>(2)?,
                "worse": r.get::<_, i64>(3)?,
            }))
        })?;
        rows.collect()
    }

    /// Grava no histórico o que mudou em cada disco com leitura, como alerts.smart_save. False se alguma gravação falhou.
    pub fn smart_save(&self, discos: &[Value], now: f64) -> rusqlite::Result<bool> {
        let mut salvou = true;
        for disco in discos {
            let Some(leitura) = alertas::smart_reading(disco) else { continue };
            let id = alertas::disk_id(disco);
            let antes = self.smart_last(&id)?;
            if Some(&leitura) != antes.as_ref() {
                let (mudancas, piora) = alertas::smart_changes(antes.as_ref(), &leitura);
                if self.save_smart(&id, &leitura, &mudancas.join("; "), piora, now).is_err() {
                    salvou = false;
                }
            }
        }
        Ok(salvou)
    }

    /// Mesmo caminho de alerts.smart_step do Python: grava o que mudou, depois as condições.
    /// Devolve (condições, se todos deram leitura, se gravou tudo).
    pub fn smart_step(&self, discos: &[Value], now: f64) -> rusqlite::Result<(Vec<Value>, bool, bool)> {
        let salvou = self.smart_save(discos, now)?;
        let log = self.smart_log()?;
        let legivel = alertas::smart_readable(discos);
        Ok((alertas::smart_conditions(discos, &log, now), legivel, salvou))
    }

    /// Alertas abertos: (id, key, started, notified, hidden).
    pub fn open_alerts(&self) -> rusqlite::Result<Vec<(i64, String, f64, Option<f64>, bool)>> {
        let mut q = self
            .conn
            .prepare("SELECT id, key, started, notified, hidden FROM alerts WHERE ended IS NULL ORDER BY id")?;
        let rows = q.query_map([], |r| {
            Ok((
                r.get::<_, i64>(0)?,
                r.get::<_, String>(1)?,
                r.get::<_, i64>(2)? as f64,
                r.get::<_, Option<i64>>(3)?.map(|n| n as f64),
                r.get::<_, i64>(4)? != 0,
            ))
        })?;
        rows.collect()
    }

    pub fn open_alert(&self, c: &Cond, started: f64) -> rusqlite::Result<i64> {
        self.conn.query_row(
            "INSERT INTO alerts (key, kind, app, text, started) VALUES (?1, ?2, ?3, ?4, ?5) RETURNING id",
            params![c.key, c.kind, c.app, c.text, started as i64],
            |r| r.get(0),
        )
    }

    pub fn update_alert(&self, id: i64, text: &str) -> rusqlite::Result<()> {
        self.conn
            .execute("UPDATE alerts SET text = ?1 WHERE id = ?2 AND text <> ?1", params![text, id])
            .map(|_| ())
    }

    pub fn close_alert(&self, id: i64, ended: f64) -> rusqlite::Result<()> {
        self.conn
            .execute("UPDATE alerts SET ended = ?1 WHERE id = ?2", params![ended as i64, id])
            .map(|_| ())
    }

    pub fn last_notified(&self, key: &str) -> rusqlite::Result<Option<f64>> {
        let at: Option<Option<i64>> = self
            .conn
            .query_row("SELECT max(notified) FROM alerts WHERE key = ?1", params![key], |r| r.get(0))
            .optional()?;
        Ok(at.flatten().map(|n| n as f64))
    }

    pub fn mark_notified(&self, id: i64, now: f64) -> rusqlite::Result<()> {
        self.conn
            .execute("UPDATE alerts SET notified = ?1 WHERE id = ?2", params![now as i64, id])
            .map(|_| ())
    }

    /// None esconde todos; Some(ids) só esses. A linha fica até vencer.
    /// Histórico de alertas, do mais novo para o mais antigo, como history.alerts (sem os ocultos).
    /// limit 0 significa sem limite, como no Python (limit or -1); before é o cursor por id.
    pub fn alerts_history(&self, limit: i64, before: Option<i64>) -> rusqlite::Result<Vec<Value>> {
        let mut q = self.conn.prepare(
            "SELECT id, kind, app, text, started, ended, notified FROM alerts \
             WHERE hidden = 0 AND (?1 IS NULL OR id < ?1) ORDER BY id DESC LIMIT ?2",
        )?;
        let limite = if limit == 0 { -1 } else { limit };
        let linhas = q.query_map(params![before, limite], |r| {
            let started: i64 = r.get(4)?;
            let ended: Option<i64> = r.get(5)?;
            let notified: Option<i64> = r.get(6)?;
            Ok(json!({
                "id": r.get::<_, i64>(0)?,
                "kind": r.get::<_, String>(1)?,
                "app": r.get::<_, String>(2)?,
                "text": r.get::<_, String>(3)?,
                "started": crate::rotas_host::iso(started),
                "ended": ended.map(crate::rotas_host::iso),
                "notified": notified.unwrap_or(0) != 0,
            }))
        })?;
        linhas.collect()
    }

    pub fn hide_alerts(&self, ids: Option<&[i64]>) -> rusqlite::Result<()> {
        match ids {
            None => self.conn.execute("UPDATE alerts SET hidden = 1 WHERE hidden = 0", []).map(|_| ()),
            Some(ids) => {
                for id in ids {
                    self.conn.execute("UPDATE alerts SET hidden = 1 WHERE id = ?1", params![id])?;
                }
                Ok(())
            }
        }
    }
}

#[derive(Clone)]
struct Item {
    since: f64,
    seen: f64,
    alert: bool,
    id: Option<i64>,
    sent: Option<f64>,
    hidden: bool,
}

fn grava<T>(res: rusqlite::Result<T>) -> Option<T> {
    match res {
        Ok(v) => Some(v),
        Err(e) => {
            eprintln!("[alertas] não gravou no histórico: {e}");
            None
        }
    }
}

pub struct Tracker {
    store: Store,
    open: BTreeMap<String, Item>,
    last_sent: HashMap<String, f64>,
}

impl Tracker {
    pub fn store(&self) -> &Store {
        &self.store
    }

    pub fn new(store: Store, now: f64) -> Tracker {
        let open = store
            .open_alerts()
            .unwrap_or_default()
            .into_iter()
            .map(|(id, key, started, notified, hidden)| {
                (key, Item { since: started, seen: now, alert: true, id: Some(id), sent: notified, hidden })
            })
            .collect();
        Tracker { store, open, last_sent: HashMap::new() }
    }

    /// Registra o que mudou e devolve os alertas a enviar agora. Quem envia chama mark_sent.
    pub fn step(&mut self, conditions: &[Cond], settings: &Value, now: f64, unread: &[&str]) -> Vec<Cond> {
        let wait = settings["wait_minutes"].as_f64().unwrap_or(0.0) * 60.0;
        // Como dict do Python: chave na ordem da primeira aparição, valor da última.
        let mut order: Vec<&str> = Vec::new();
        let mut current: HashMap<&str, &Cond> = HashMap::new();
        for c in conditions {
            if !current.contains_key(c.key.as_str()) {
                order.push(c.key.as_str());
            }
            current.insert(c.key.as_str(), c);
        }
        for key in &order {
            let c = current[key];
            let item = self.open.entry((*key).to_string()).or_insert(Item {
                since: now,
                seen: now,
                alert: false,
                id: None,
                sent: None,
                hidden: false,
            });
            item.seen = now;
            item.alert = item.alert || now - item.since >= wait || c.kind == "smart" || c.kind == "backup";
            if let Some(id) = item.id {
                grava(self.store.update_alert(id, &c.text));
            } else if item.alert {
                item.id = grava(self.store.open_alert(c, item.since));
                if let (Some(id), Some(sent)) = (item.id, item.sent) {
                    grava(self.store.mark_notified(id, sent));
                }
                if let (Some(id), true) = (item.id, item.hidden) {
                    grava(self.store.hide_alerts(Some(&[id])));
                }
            }
        }
        let keys: Vec<String> = self.open.keys().cloned().collect();
        for key in keys {
            let item = self.open[&key].clone();
            let kind = key.split(':').next().unwrap_or("");
            if unread.contains(&kind) {
                self.open.get_mut(&key).unwrap().seen = now;
            } else if !current.contains_key(key.as_str()) && now - item.seen >= wait {
                if let Some(id) = item.id {
                    grava(self.store.close_alert(id, item.seen));
                }
                self.open.remove(&key);
            }
        }

        if alertas::is_quiet(&settings["quiet"], now) {
            return Vec::new();
        }
        let repeat = settings["repeat_hours"].as_f64().unwrap_or(0.0) * HOUR;
        let mut send = Vec::new();
        for key in &order {
            let item = &self.open[*key];
            if !item.alert || item.sent.is_some() || item.hidden {
                continue;
            }
            let ultimo_banco = grava(self.store.last_notified(key)).flatten().unwrap_or(0.0);
            let last = self.last_sent.get(*key).copied().unwrap_or(0.0).max(ultimo_banco);
            if last != 0.0 && now - last < repeat {
                continue;
            }
            send.push(current[key].clone());
        }
        send
    }

    pub fn mark_sent(&mut self, sent: &[Cond], now: f64) {
        for c in sent {
            if let Some(item) = self.open.get_mut(&c.key) {
                item.sent = Some(now);
                self.last_sent.insert(c.key.clone(), now);
                if let Some(id) = item.id {
                    grava(self.store.mark_notified(id, now));
                }
            }
        }
    }

    /// Exclui alertas pela chave (os de agora) ou pela linha do histórico, igual a Tracker.delete.
    /// O item fica escondido mesmo se a gravação falhar; o erro sobe para a rota responder 503.
    pub fn delete(&mut self, keys: &[String], ids: &[i64], everything: bool) -> rusqlite::Result<()> {
        let mut linhas: std::collections::BTreeSet<i64> = ids.iter().copied().collect();
        for (key, item) in self.open.iter_mut() {
            if everything || keys.contains(key) || item.id.is_some_and(|id| linhas.contains(&id)) {
                item.hidden = true;
                if let Some(id) = item.id {
                    linhas.insert(id);
                }
            }
        }
        let lista: Vec<i64> = linhas.into_iter().collect();
        self.store.hide_alerts(if everything { None } else { Some(&lista) })
    }

    pub fn hidden(&self, key: &str) -> bool {
        self.open.get(key).is_some_and(|i| i.hidden)
    }

    pub fn since(&self, key: &str) -> Option<f64> {
        self.open.get(key).map(|i| i.since)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    /// Lê a linha do tempo, roda em um banco novo (ou no banco copiado no handover) e compara os envios.
    fn roda(store: Store, rodadas: &[Value], inicio: usize, t0: f64, settings: &Value, envios: &[Value]) {
        let mut tracker = Tracker::new(store, t0 + 60.0 * inicio as f64);
        for (i, rodada) in rodadas.iter().enumerate().skip(inicio) {
            let now = t0 + 60.0 * i as f64;
            let conds: Vec<Cond> = rodada["condicoes"].as_array().unwrap().iter().map(Cond::from_value).collect();
            let unread: Vec<&str> = rodada["unread"].as_array().unwrap().iter().map(|v| v.as_str().unwrap()).collect();
            let send = tracker.step(&conds, settings, now, &unread);
            if !send.is_empty() {
                tracker.mark_sent(&send, now);
            }
            let chaves: Vec<String> = send.iter().map(|c| c.key.clone()).collect();
            let esperado: Vec<String> = envios[i].as_array().unwrap().iter().map(|v| v.as_str().unwrap().to_string()).collect();
            assert_eq!(chaves, esperado, "rodada {i}");
        }
    }

    fn fixture() -> Value {
        serde_json::from_str(include_str!("../../tests/fixtures/laco_alertas_casos.json")).unwrap()
    }

    #[test]
    fn excluir_alertas_como_o_python() {
        // tests/gerar_alertas_excluir.py: envios, GET /api/alerts e histórico depois de cada exclusão.
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/alertas_excluir_casos.json")).unwrap();
        let t0 = f["t0"].as_f64().unwrap();
        let mut tracker = Tracker::new(Store::open_memory().unwrap(), t0);
        for (i, rodada) in f["rodadas"].as_array().unwrap().iter().enumerate() {
            let now = t0 + 60.0 * i as f64;
            let conds: Vec<Cond> = rodada["condicoes"].as_array().unwrap().iter().map(Cond::from_value).collect();
            let send = tracker.step(&conds, &f["settings"], now, &[]);
            if !send.is_empty() {
                tracker.mark_sent(&send, now);
            }
            let chaves: Vec<&str> = send.iter().map(|c| c.key.as_str()).collect();
            let esperado: Vec<&str> = rodada["envios"].as_array().unwrap().iter().map(|v| v.as_str().unwrap()).collect();
            assert_eq!(chaves, esperado, "envios da rodada {i}");
            if let Some(ex) = rodada["exclusao"].as_object() {
                let keys: Vec<String> = ex["keys"].as_array().unwrap().iter().map(|v| v.as_str().unwrap().to_string()).collect();
                let ids: Vec<i64> = ex["ids"].as_array().unwrap().iter().map(|v| v.as_i64().unwrap()).collect();
                tracker.delete(&keys, &ids, ex["all"].as_bool().unwrap()).unwrap();
            }
            let agora: Vec<Value> = crate::alertas_laco::visao_agora(&tracker, &conds, now)
                .into_iter()
                .filter(|a| !tracker.hidden(a["key"].as_str().unwrap()))
                .collect();
            assert_eq!(Value::Array(agora), rodada["alertas"], "GET /api/alerts da rodada {i}");
            let historico = tracker.store().alerts_history(100, None).unwrap();
            assert_eq!(Value::Array(historico), rodada["historico"], "histórico da rodada {i}");
        }
    }

    #[test]
    fn mesmos_envios_do_python_em_toda_a_linha_do_tempo() {
        let f = fixture();
        let store = Store::open_memory().unwrap();
        roda(store, f["rodadas"].as_array().unwrap(), 0, f["t0"].as_f64().unwrap(), &f["settings"], f["envios"].as_array().unwrap());
    }

    #[test]
    fn assume_o_banco_do_python_no_meio_de_um_alerta_sem_reenviar() {
        let f = fixture();
        let dir = std::env::temp_dir().join(format!("verticelab-laco-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let caminho = dir.join("history.db");
        let snapshot = base64_decode(f["banco_na_rodada_handover"].as_str().unwrap());
        std::fs::write(&caminho, snapshot).unwrap();
        let handover = f["handover"].as_u64().unwrap() as usize;
        let store = Store::open(&caminho).unwrap();
        roda(store, f["rodadas"].as_array().unwrap(), handover + 1, f["t0"].as_f64().unwrap(), &f["settings"], f["envios"].as_array().unwrap());
        std::fs::remove_dir_all(&dir).ok();
    }

    fn base64_decode(texto: &str) -> Vec<u8> {
        use base64::{engine::general_purpose::STANDARD, Engine};
        STANDARD.decode(texto).unwrap()
    }

    #[test]
    fn quiet_sem_envio_e_wait_zero_envia_na_hora() {
        let settings = json!({"wait_minutes": 0, "repeat_hours": 6, "quiet": {"enabled": false, "start": "22:00", "end": "07:00", "timezone": "UTC"}});
        let mut tracker = Tracker::new(Store::open_memory().unwrap(), 0.0);
        let c = Cond { key: "smart:X".into(), kind: "smart".into(), app: "".into(), text: "falha".into() };
        let send = tracker.step(&[c.clone()], &settings, 0.0, &[]);
        assert_eq!(send, vec![c]);
    }
}

#[cfg(test)]
mod smart_tests {
    use super::*;

    /// tests/fixtures/smart_estado_casos.json: sequência de leituras do SMART pelo caminho do Python.
    #[test]
    fn sequencia_do_smart_bate_com_o_fixture_do_python() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/smart_estado_casos.json")).unwrap();
        let store = Store::open_memory().unwrap();
        for caso in casos {
            let agora = caso["agora"].as_f64().unwrap();
            let discos = caso["discos"].as_array().unwrap();
            let (condicoes, legivel, salvou) = store.smart_step(discos, agora).unwrap();
            let esperado = &caso["esperado"];
            assert_eq!(Value::Array(condicoes), esperado["condicoes"], "{}", caso["nome"]);
            assert_eq!(legivel, esperado["legivel"].as_bool().unwrap(), "{}", caso["nome"]);
            assert_eq!(salvou, esperado["salvou"].as_bool().unwrap(), "{}", caso["nome"]);
        }
    }
}

#[cfg(test)]
mod comparacao_tests {
    use super::*;

    /// 600 rodadas: as mesmas entradas brutas e os mesmos envios do Python (tests/gerar_comparacao_laco.py).
    #[test]
    fn seiscentas_rodadas_batem_com_o_python() {
        let entradas: Value = serde_json::from_str(include_str!("../../tests/fixtures/entradas_laco_casos.json")).unwrap();
        let esperado: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/comparacao_laco_casos.json")).unwrap();
        let t0 = entradas["t0"].as_f64().unwrap();
        let rodadas = entradas["rodadas"].as_array().unwrap();
        assert_eq!(rodadas.len(), esperado.len());
        let mut tracker = Tracker::new(Store::open_memory().unwrap(), t0);
        for (i, entrada) in rodadas.iter().enumerate() {
            let agora = entrada["agora"].as_f64().unwrap();
            let backup = alertas_backup_de(entrada);
            let (encontrados, nao_lidos, _) = compoe(tracker.store(), entrada, &backup, agora, true).unwrap();
            let envio = tracker.step(&encontrados, &entrada["configuracao"], agora, &nao_lidos);
            if !envio.is_empty() {
                tracker.mark_sent(&envio, agora);
            }
            let chaves: Vec<&str> = envio.iter().map(|c| c.key.as_str()).collect();
            let esp_envios: Vec<&str> = esperado[i]["envios"].as_array().unwrap().iter().map(|v| v.as_str().unwrap()).collect();
            let esp_nao: Vec<&str> = esperado[i]["nao_lidos"].as_array().unwrap().iter().map(|v| v.as_str().unwrap()).collect();
            assert_eq!(chaves, esp_envios, "envios na rodada {}", i);
            assert_eq!(nao_lidos, esp_nao, "não lidos na rodada {}", i);
        }
    }

    fn alertas_backup_de(entrada: &Value) -> Vec<Value> {
        crate::alertas_backup::alertas(entrada["backup_estado"].as_str())
    }
}

#[cfg(test)]
mod porte_test_history_atividade {
    use super::*;

    fn banco() -> Store {
        Store::open_memory().unwrap()
    }

    #[test]
    fn continua_depois_de_reabrir() {
        let dir = std::env::temp_dir().join(format!("vl-atv-{}", std::process::id()));
        let _ = std::fs::create_dir_all(&dir);
        let path = dir.join("history.db");
        let _ = std::fs::remove_file(&path);
        {
            let s = Store::open(&path).unwrap();
            s.add_activity("app", "wiki reiniciado", 1_700_000_000).unwrap();
        }
        let s = Store::open(&path).unwrap();
        let itens = s.activity(30, None, "", "", &[]).unwrap();
        assert_eq!(itens[0]["detail"], "wiki reiniciado");
        assert_eq!(itens[0]["time"], "2023-11-14T22:13:20Z");
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn paginas_nao_repetem() {
        let s = banco();
        for i in 0..5 {
            s.add_activity("app", &i.to_string(), 1_700_000_000 + i).unwrap();
        }
        let primeira = s.activity(2, None, "", "", &[]).unwrap();
        let ultimo = primeira.last().unwrap()["id"].as_i64().unwrap();
        let segunda = s.activity(2, Some(ultimo), "", "", &[]).unwrap();
        let detalhes: Vec<&str> = primeira.iter().chain(segunda.iter()).map(|a| a["detail"].as_str().unwrap()).collect();
        assert_eq!(detalhes, vec!["4", "3", "2", "1"]);
    }

    #[test]
    fn busca_filtra_e_trata_curinga_como_texto() {
        let s = banco();
        s.add_activity("app", "wiki 100% pronto", 1_700_000_000).unwrap();
        s.add_activity("app", "blog pronto", 1_700_000_000).unwrap();
        assert_eq!(s.activity(30, None, "WIKI", "", &[]).unwrap().len(), 1);
        assert_eq!(s.activity(30, None, "%", "", &[]).unwrap().len(), 1);
        assert!(s.activity(30, None, "", "", &["app".to_string()]).unwrap().is_empty());
    }

    #[test]
    fn limpeza_por_idade_e_quantidade() {
        let s = banco();
        let agora = 1_800_000_000i64;
        s.add_activity("app", "antigo", agora - 91 * 86400).unwrap();
        for i in 0..(ATIVIDADE_MAX + 10) {
            s.add_activity("app", &i.to_string(), agora).unwrap();
        }
        s.prune_activity(agora).unwrap();
        let itens = s.activity(0, None, "", "", &[]).unwrap();
        assert_eq!(itens.len() as i64, ATIVIDADE_MAX);
        assert!(itens.iter().all(|a| a["detail"] != "antigo"));
    }

    #[test]
    fn arquivo_corrompido_nao_impede_de_abrir() {
        let dir = std::env::temp_dir().join(format!("vl-corr-{}", std::process::id()));
        let _ = std::fs::create_dir_all(&dir);
        let path = dir.join("history.db");
        std::fs::write(&path, b"lixo".repeat(5000)).unwrap();
        let s = Store::open(&path).unwrap();
        assert!(s.activity(30, None, "", "", &[]).unwrap().is_empty());
        assert!(dir.join("history.corrompido").exists());
        let _ = std::fs::remove_dir_all(&dir);
    }
}
