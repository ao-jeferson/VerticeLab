//! Rotas /api/widgets/* do Início, respondidas pelo Rust. Porta das rotas de app/main.py.
//!
//! Cada função devolve (status, corpo JSON), para ser testada sem subir o servidor. Os erros
//! seguem o Python: 404 widget removido, 400 dado recusado, 409 nota de outro aparelho e
//! 507 sem espaço em disco. Diferença conhecida: um `kind` desconhecido vira 422 (como no
//! FastAPI), com o detalhe em texto, e não a lista de erros do pydantic.

use crate::home_widgets::{Store, WidgetError, LIMIT, MAX_HEIGHT, MAX_TASKS};
use crate::validacao::{self, Erros};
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

pub fn order(store: &Store, owner: &str, body: &Value) -> (StatusCode, Value) {
    let obj = match validacao::objeto(body) {
        Ok(o) => o,
        Err(e) => return validacao::resposta(e),
    };
    let mut erros: Erros = Vec::new();
    let ids = validacao::lista(obj, &[json!("body")], "ids", LIMIT, &mut erros, |x, pai, e| validacao::texto_solto(x, pai, e));
    match validacao::fim(ids, erros) {
        Ok(Some(ids)) => ok(store.reorder(owner, &ids), |items| json!({"widgets": items})),
        Ok(None) => (StatusCode::UNPROCESSABLE_ENTITY, json!({"detail": []})),
        Err(r) => r,
    }
}

pub fn place(store: &Store, owner: &str, id: &str, body: &Value) -> (StatusCode, Value) {
    let obj = match validacao::objeto(body) {
        Ok(o) => o,
        Err(e) => return validacao::resposta(e),
    };
    let mut erros: Erros = Vec::new();
    let nome = validacao::texto(obj, &[json!("body")], "name", None, None, &mut erros);
    let regiao = validacao::texto(obj, &[json!("body")], "region", None, Some(""), &mut erros);
    let lat = validacao::real(obj, &[json!("body")], "lat", &mut erros);
    let lon = validacao::real(obj, &[json!("body")], "lon", &mut erros);
    match validacao::fim((nome, regiao, lat, lon), erros) {
        Ok((Some(name), Some(region), Some(lat), Some(lon))) => {
            ok(store.set_place(owner, id, &json!({"name": name, "region": region, "lat": lat, "lon": lon})), |w| w)
        }
        Ok(_) => (StatusCode::UNPROCESSABLE_ENTITY, json!({"detail": []})),
        Err(r) => r,
    }
}

pub fn tasks(store: &Store, owner: &str, id: &str, body: &Value) -> (StatusCode, Value) {
    let obj = match validacao::objeto(body) {
        Ok(o) => o,
        Err(e) => return validacao::resposta(e),
    };
    let mut erros: Erros = Vec::new();
    let itens = validacao::lista(obj, &[json!("body")], "items", MAX_TASKS, &mut erros, |x, pai, e| {
        let Ok(t) = validacao::objeto(x) else {
            e.push(validacao::erro("model_attributes_type", pai.to_vec(), "Input should be a valid dictionary or object to extract fields from", x, None));
            return None;
        };
        let id = validacao::texto(t, pai, "id", Some(40), None, e);
        let text = validacao::texto(t, pai, "text", Some(400), None, e);
        let done = validacao::booleano(t, pai, "done", false, e);
        Some(json!({"id": id?, "text": text?, "done": done?}))
    });
    match validacao::fim(itens, erros) {
        Ok(Some(itens)) => ok(store.set_tasks(owner, id, &itens), |w| w),
        Ok(None) => (StatusCode::UNPROCESSABLE_ENTITY, json!({"detail": []})),
        Err(r) => r,
    }
}

pub fn span(store: &Store, owner: &str, id: &str, body: &Value) -> (StatusCode, Value) {
    let obj = match validacao::objeto(body) {
        Ok(o) => o,
        Err(e) => return validacao::resposta(e),
    };
    let mut erros: Erros = Vec::new();
    let span = validacao::inteiro(obj, &[json!("body")], "span", None, None, &mut erros);
    let span = match span {
        Some(v) if v == 1 || v == 2 => Some(v),
        Some(v) => {
            erros.push(validacao::erro("literal_error", vec![json!("body"), json!("span")], "Input should be 1 or 2", &json!(v), Some(json!({"expected": "1 or 2"}))));
            None
        }
        None => None,
    };
    match validacao::fim(span, erros) {
        Ok(Some(span)) => ok(store.set_span(owner, id, span), |w| w),
        Ok(None) => (StatusCode::UNPROCESSABLE_ENTITY, json!({"detail": []})),
        Err(r) => r,
    }
}

pub fn height(store: &Store, owner: &str, id: &str, body: &Value) -> (StatusCode, Value) {
    let obj = match validacao::objeto(body) {
        Ok(o) => o,
        Err(e) => return validacao::resposta(e),
    };
    let mut erros: Erros = Vec::new();
    let altura = validacao::inteiro(obj, &[json!("body")], "height", Some(0), Some(MAX_HEIGHT), &mut erros);
    match validacao::fim(altura, erros) {
        Ok(Some(altura)) => ok(store.set_height(owner, id, altura), |w| w),
        Ok(None) => (StatusCode::UNPROCESSABLE_ENTITY, json!({"detail": []})),
        Err(r) => r,
    }
}

pub fn note(store: &Store, owner: &str, id: &str, body: &Value) -> (StatusCode, Value) {
    let obj = match validacao::objeto(body) {
        Ok(o) => o,
        Err(e) => return validacao::resposta(e),
    };
    let mut erros: Erros = Vec::new();
    let rev = validacao::inteiro(obj, &[json!("body")], "rev", None, None, &mut erros);
    let title = validacao::texto(obj, &[json!("body")], "title", None, Some(""), &mut erros);
    let text = validacao::texto(obj, &[json!("body")], "text", None, Some(""), &mut erros);
    match validacao::fim((rev, title, text), erros) {
        Ok((Some(rev), Some(title), Some(text))) => ok(store.save_note(owner, id, rev, &title, &text), |w| w),
        Ok(_) => (StatusCode::UNPROCESSABLE_ENTITY, json!({"detail": []})),
        Err(r) => r,
    }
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
        let (st, body) = note(&s, "c", &id, &json!({"rev": 5, "title": "Lista", "text": "x"}));
        assert_eq!(st, StatusCode::CONFLICT);
        assert_eq!(body["code"], "conflict");
    }

    #[test]
    fn altura_e_largura_recusam_fora_do_limite() {
        let s = store("limites");
        let (_, w) = create(&s, "c", CreateBody { kind: "clock".into(), title: String::new(), target: String::new(), place: None });
        let id = w["id"].as_str().unwrap().to_string();
        assert_eq!(span(&s, "c", &id, &json!({"span": 3})).0, StatusCode::UNPROCESSABLE_ENTITY);
        assert_eq!(height(&s, "c", &id, &json!({"height": 50})).0, StatusCode::BAD_REQUEST);
        assert_eq!(height(&s, "c", &id, &json!({"height": 0})).0, StatusCode::OK);
    }

    #[test]
    fn erros_422_batem_com_o_pydantic() {
        // Fixtures geradas pelo próprio Pydantic/FastAPI do projeto (tests/fixtures/gerar_erros_pydantic.py).
        let fixture: serde_json::Map<String, Value> =
            serde_json::from_str(include_str!("../tests/fixtures/erros_pydantic.json")).unwrap();
        let s = store("pydantic");
        let casos: Vec<(&str, (StatusCode, Value))> = vec![
            ("nota_rev_texto", note(&s, "c", "x", &json!({"rev": "x"}))),
            ("nota_rev_ausente", note(&s, "c", "x", &json!({"title": "a"}))),
            ("nota_title_numero", note(&s, "c", "x", &json!({"rev": 1, "title": 5}))),
            ("nota_rev_decimal", note(&s, "c", "x", &json!({"rev": 1.5}))),
            ("span_3", span(&s, "c", "x", &json!({"span": 3}))),
            ("span_ausente", span(&s, "c", "x", &json!({}))),
            ("altura_99999", height(&s, "c", "x", &json!({"height": 99999}))),
            ("altura_negativa", height(&s, "c", "x", &json!({"height": -1}))),
            ("altura_texto", height(&s, "c", "x", &json!({"height": "x"}))),
            ("tarefa_texto_longo", tasks(&s, "c", "x", &json!({"items": [{"id": "a", "text": "x".repeat(401)}]}))),
            ("tarefa_sem_texto", tasks(&s, "c", "x", &json!({"items": [{"id": "a", "done": true}]}))),
            ("tarefa_done_texto", tasks(&s, "c", "x", &json!({"items": [{"id": "a", "text": "t", "done": "talvez"}]}))),
            ("tarefas_nao_lista", tasks(&s, "c", "x", &json!({"items": "x"}))),
            ("ordem_muitos", order(&s, "c", &json!({"ids": vec!["x"; 201]}))),
            ("corpo_lista", span(&s, "c", "x", &json!([1, 2]))),
            ("lugar_lat_texto", place(&s, "c", "x", &json!({"name": "Rio", "lat": "x", "lon": 1}))),
            ("lugar_sem_nome", place(&s, "c", "x", &json!({"lat": 1, "lon": 1}))),
            ("lugar_lon_ausente", place(&s, "c", "x", &json!({"name": "Rio", "lat": 1}))),
            ("lugar_region_numero", place(&s, "c", "x", &json!({"name": "Rio", "region": 5, "lat": 1, "lon": 1}))),
            ("corpo_nulo", span(&s, "c", "x", &Value::Null)),
        ];
        for (nome, (st, corpo)) in casos {
            let esperado = &fixture[nome];
            assert_eq!(st.as_u16() as i64, esperado["status"].as_i64().unwrap(), "status de {nome}");
            assert_eq!(corpo, esperado["corpo"], "corpo de {nome}");
        }
    }
}
