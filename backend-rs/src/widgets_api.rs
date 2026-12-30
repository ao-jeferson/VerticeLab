//! Rotas /api/widgets/* do Início, respondidas pelo Rust. Porta das rotas de app/main.py.
//!
//! Cada função devolve (status, corpo JSON), para ser testada sem subir o servidor. Os erros
//! seguem o Python: 404 widget removido, 400 dado recusado, 409 nota de outro aparelho e
//! 507 sem espaço em disco. Diferença conhecida: um `kind` desconhecido vira 422 (como no
//! FastAPI), com o detalhe em texto, e não a lista de erros do pydantic.

use crate::home_widgets::{Store, WidgetError, LIMIT};
use axum::http::StatusCode;
use serde::Deserialize;
use serde_json::{json, Value};

pub const KINDS: &[&str] = &[
    "weather", "notes", "container", "service", "clock", "countdown", "feed", "minecraft", "trello",
    "uptime-kuma", "calendar", "github", "link", "tasks", "pomodoro", "image", "alerts", "rates",
    "qrcode", "vikunja",
];

#[derive(Deserialize)]
pub struct CreateBody {
    pub kind: String,
    #[serde(default)]
    pub title: String,
    #[serde(default)]
    pub target: String,
    #[serde(default)]
    pub place: Option<Value>,
}

#[derive(Deserialize)]
pub struct OrderBody {
    pub ids: Vec<String>,
}

#[derive(Deserialize)]
pub struct SpanBody {
    pub span: i64,
}

#[derive(Deserialize)]
pub struct HeightBody {
    pub height: i64,
}

#[derive(Deserialize)]
pub struct NoteBody {
    pub rev: i64,
    #[serde(default)]
    pub title: String,
    #[serde(default)]
    pub text: String,
}

#[derive(Deserialize)]
pub struct TasksBody {
    pub items: Vec<Value>,
}

/// Erro do armazenamento, no formato de resposta do painel.
pub fn error_response(err: WidgetError) -> (StatusCode, Value) {
    match err {
        WidgetError::NotFound => (StatusCode::NOT_FOUND, json!({"detail": "Este widget já foi removido."})),
        WidgetError::Invalid(msg) => (StatusCode::BAD_REQUEST, json!({"detail": msg})),
        WidgetError::NoteConflict => (
            StatusCode::CONFLICT,
            json!({"detail": "Esta nota mudou em outro aparelho.", "code": "conflict"}),
        ),
        WidgetError::Io(_) => (
            StatusCode::INSUFFICIENT_STORAGE,
            json!({"detail": "Não foi possível gravar no servidor. Confira o espaço em disco."}),
        ),
    }
}

fn ok<T>(r: Result<T, WidgetError>, f: impl FnOnce(T) -> Value) -> (StatusCode, Value) {
    match r {
        Ok(v) => (StatusCode::OK, f(v)),
        Err(e) => error_response(e),
    }
}

pub fn list(store: &Store, owner: &str) -> (StatusCode, Value) {
    ok(store.read(owner), |items| json!({"widgets": items, "max_items": LIMIT}))
}

pub fn create(store: &Store, owner: &str, body: CreateBody) -> (StatusCode, Value) {
    if !KINDS.contains(&body.kind.as_str()) {
        return (StatusCode::UNPROCESSABLE_ENTITY, json!({"detail": "Tipo de widget desconhecido."}));
    }
    ok(store.add(owner, &body.kind, &body.title, &body.target, body.place.as_ref()), |w| w)
}

pub fn order(store: &Store, owner: &str, body: OrderBody) -> (StatusCode, Value) {
    if body.ids.len() > LIMIT {
        return (StatusCode::UNPROCESSABLE_ENTITY, json!({"detail": "Lista de widgets grande demais."}));
    }
    ok(store.reorder(owner, &body.ids), |items| json!({"widgets": items}))
}

pub fn place(store: &Store, owner: &str, id: &str, body: &Value) -> (StatusCode, Value) {
    ok(store.set_place(owner, id, body), |w| w)
}

pub fn tasks(store: &Store, owner: &str, id: &str, body: TasksBody) -> (StatusCode, Value) {
    ok(store.set_tasks(owner, id, &body.items), |w| w)
}

pub fn span(store: &Store, owner: &str, id: &str, body: SpanBody) -> (StatusCode, Value) {
    if body.span != 1 && body.span != 2 {
        return (StatusCode::UNPROCESSABLE_ENTITY, json!({"detail": "A largura pode ser 1 ou 2."}));
    }
    ok(store.set_span(owner, id, body.span), |w| w)
}

pub fn height(store: &Store, owner: &str, id: &str, body: HeightBody) -> (StatusCode, Value) {
    if !(0..=crate::home_widgets::MAX_HEIGHT).contains(&body.height) {
        return (StatusCode::UNPROCESSABLE_ENTITY, json!({"detail": "A altura está fora do limite."}));
    }
    ok(store.set_height(owner, id, body.height), |w| w)
}

pub fn note(store: &Store, owner: &str, id: &str, body: NoteBody) -> (StatusCode, Value) {
    ok(store.save_note(owner, id, body.rev, &body.title, &body.text), |w| w)
}

pub fn remove(store: &Store, owner: &str, id: &str) -> (StatusCode, Value) {
    ok(store.remove(owner, id), |_| json!({"status": "ok"}))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn store(name: &str) -> Store {
        let dir = std::env::temp_dir().join(format!("vl-wapi-{name}-{}", rand::random::<u32>()));
        Store::new(dir.join("home-widgets.json"))
    }

    #[test]
    fn lista_vazia_tem_limite_e_formato_do_painel() {
        let (st, body) = list(&store("vazia"), "c");
        assert_eq!(st, StatusCode::OK);
        assert_eq!(body, json!({"widgets": [], "max_items": 20}));
    }

    #[test]
    fn criar_e_remover_seguem_o_python() {
        let s = store("crud");
        let (st, w) = create(&s, "c", CreateBody { kind: "clock".into(), title: String::new(), target: String::new(), place: None });
        assert_eq!(st, StatusCode::OK);
        let id = w["id"].as_str().unwrap().to_string();
        assert_eq!(remove(&s, "c", &id), (StatusCode::OK, json!({"status": "ok"})));
        assert_eq!(remove(&s, "c", &id).0, StatusCode::NOT_FOUND);
    }

    #[test]
    fn tipo_desconhecido_vira_422() {
        let s = store("tipo");
        let (st, _) = create(&s, "c", CreateBody { kind: "xyz".into(), title: String::new(), target: String::new(), place: None });
        assert_eq!(st, StatusCode::UNPROCESSABLE_ENTITY);
    }

    #[test]
    fn nota_conflito_vira_409_com_codigo() {
        let s = store("conflito");
        let (_, n) = create(&s, "c", CreateBody { kind: "notes".into(), title: "Lista".into(), target: String::new(), place: None });
        let id = n["id"].as_str().unwrap().to_string();
        let (st, body) = note(&s, "c", &id, NoteBody { rev: 5, title: "Lista".into(), text: "x".into() });
        assert_eq!(st, StatusCode::CONFLICT);
        assert_eq!(body["code"], "conflict");
    }

    #[test]
    fn altura_e_largura_recusam_fora_do_limite() {
        let s = store("limites");
        let (_, w) = create(&s, "c", CreateBody { kind: "clock".into(), title: String::new(), target: String::new(), place: None });
        let id = w["id"].as_str().unwrap().to_string();
        assert_eq!(span(&s, "c", &id, SpanBody { span: 3 }).0, StatusCode::UNPROCESSABLE_ENTITY);
        assert_eq!(height(&s, "c", &id, HeightBody { height: 50 }).0, StatusCode::BAD_REQUEST);
        assert_eq!(height(&s, "c", &id, HeightBody { height: 0 }).0, StatusCode::OK);
    }
}
