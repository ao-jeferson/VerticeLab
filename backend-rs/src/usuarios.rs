//! GET /api/users (listar), POST /api/users (criar), DELETE /api/users/{username} (remover).
//! Mesmo auth.json do Python, paridade total.

use crate::{auth::SessionUser, err, AppState};
use axum::{
    extract::{Extension, Path, State},
    http::StatusCode,
    response::IntoResponse,
    Json,
};
use serde::Deserialize;
use serde_json::{json, Value};

#[derive(Deserialize)]
pub struct UserCreateRequest {
    pub username: String,
    pub password: String,
    #[serde(default)]
    pub role: String,
    #[serde(default)]
    pub language: String,
}

pub async fn list(State(st): State<AppState>, Extension(user): Extension<SessionUser>) -> impl IntoResponse {
    let usuarios = st.auth.list_users();
    let idiomas = json!(["en", "pt-BR", "es"]);
    Json(json!({
        "users": usuarios,
        "languages": idiomas,
    }))
}

pub async fn create(
    State(st): State<AppState>,
    Extension(user): Extension<SessionUser>,
    Json(req): Json<UserCreateRequest>,
) -> impl IntoResponse {
    if !user.is_admin {
        return err(StatusCode::FORBIDDEN, "Só administradores criam usuários.");
    }

    let role = if req.role.is_empty() { "user" } else { &req.role };
    let language = if req.language.is_empty() { "en" } else { &req.language };

    if let Err(e) = st.auth.create_user(&req.username.trim(), &req.password, role, language) {
        return err(StatusCode::BAD_REQUEST, e);
    }

    // Log activity
    let detail = format!("usuário criado: {} ({})", req.username.trim(), role);
    if let Err(e) = crate::historico_atividade::registra(
        &std::path::PathBuf::from(std::env::var("VERTICELAB_DATA_DIR").unwrap_or_else(|_| "/var/lib/verticelab".into())),
        "usuários",
        &detail,
    ) {
        eprintln!("[historico] não gravou: {e}");
    }

    let usuarios = st.auth.list_users();
    Json(usuarios).into_response()
}

pub async fn delete(
    State(st): State<AppState>,
    Extension(user): Extension<SessionUser>,
    Path(username): Path<String>,
) -> impl IntoResponse {
    if !user.is_admin {
        return err(StatusCode::FORBIDDEN, "Só administradores removem usuários.");
    }

    if let Err(e) = st.auth.delete_user(&username, &user.username) {
        let status = if e.contains("não encontrado") || e.contains("KeyError") {
            StatusCode::NOT_FOUND
        } else {
            StatusCode::BAD_REQUEST
        };
        return err(status, e);
    }

    // Log activity
    let detail = format!("usuário removido: {}", username);
    if let Err(e) = crate::historico_atividade::registra(
        &std::path::PathBuf::from(std::env::var("VERTICELAB_DATA_DIR").unwrap_or_else(|_| "/var/lib/verticelab".into())),
        "usuários",
        &detail,
    ) {
        eprintln!("[historico] não gravou: {e}");
    }

    let usuarios = st.auth.list_users();
    Json(usuarios).into_response()
}
