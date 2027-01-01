//! Integrações da Home: login uma vez, muitos widgets. Segredo fica só no servidor.
use crate::{auth::SessionUser, err, AppState};
use axum::{extract::{Extension, Path, State}, http::StatusCode, response::{IntoResponse, Response}, Json};
use serde::{Deserialize, Serialize};
use serde_json::{json, Map, Value};
use std::{collections::BTreeMap, fs, path::{Path as FsPath, PathBuf}, sync::Mutex, time::Duration};
static LOCK: Mutex<()> = Mutex::new(());
pub const KINDS: &[&str] = &["jellyfin","sonarr","radarr","qbittorrent","home-assistant","pihole","uptime-kuma","immich","calendar-rss"];
#[derive(Clone, Serialize, Deserialize, Default)]
struct Stored { url:String, #[serde(default)] username:String, #[serde(default)] secret:String, #[serde(default)] params:BTreeMap<String,String> }
#[derive(Deserialize, Default)]
pub struct In { #[serde(default)] pub url:String, #[serde(default)] pub username:String, #[serde(default)] pub secret:Option<String>, #[serde(default)] pub params:BTreeMap<String,String> }
fn file()->PathBuf{PathBuf::from(std::env::var("VERTICELAB_DATA_DIR").unwrap_or_else(|_|"/var/lib/verticelab".into())).join("home-integrations.json")}
fn read_all(f:&FsPath)->Result<Map<String,Value>,String>{match fs::read_to_string(f){Ok(t)=>serde_json::from_str(&t).map_err(|e|e.to_string()),Err(e) if e.kind()==std::io::ErrorKind::NotFound=>Ok(Map::new()),Err(e)=>Err(e.to_string())}}
fn write_all(f:&FsPath,d:&Map<String,Value>)->Result<(),String>{if let Some(dir)=f.parent(){fs::create_dir_all(dir).map_err(|e|e.to_string())?}let tmp=f.with_extension("tmp");fs::write(&tmp,serde_json::to_string(d).map_err(|e|e.to_string())?).map_err(|e|e.to_string())?;#[cfg(unix)]{use std::os::unix::fs::PermissionsExt;let _=fs::set_permissions(&tmp,fs::Permissions::from_mode(0o600));}fs::rename(&tmp,f).map_err(|e|e.to_string())}
fn clean(kind:&str, input:&In, old:Option<&Stored>)->Result<Stored,String>{
 if !KINDS.contains(&kind){return Err("Integração desconhecida.".into())}
 let url=input.url.trim().trim_end_matches('/').to_string();
 let parsed=reqwest::Url::parse(&url).map_err(|_|"Endereço inválido.".to_string())?;
 if !matches!(parsed.scheme(),"http"|"https")||parsed.host_str().is_none()||!parsed.username().is_empty()||parsed.password().is_some(){return Err("Use endereço http/https sem credencial embutida.".into())}
 if url.len()>500||input.username.len()>200||input.params.len()>20||input.params.iter().any(|(k,v)|k.len()>60||v.len()>500){return Err("Integração grande demais.".into())}
 let secret=match &input.secret{Some(s) if !s.is_empty()=>s.clone(),_=>old.map(|o|o.secret.clone()).unwrap_or_default()};
 if secret.len()>2000{return Err("Segredo grande demais.".into())}
 Ok(Stored{url,username:input.username.trim().into(),secret,params:input.params.clone()})
}
fn public(kind:&str,s:&Stored)->Value{json!({"kind":kind,"url":s.url,"username":s.username,"params":s.params,"hasSecret":!s.secret.is_empty(),"configured":true})}
fn user_map<'a>(data:&'a Map<String,Value>,user:&str)->BTreeMap<String,Stored>{data.get(user).and_then(|v|serde_json::from_value(v.clone()).ok()).unwrap_or_default()}
pub async fn list(Extension(user):Extension<SessionUser>)->Response{
 let _g=LOCK.lock().unwrap_or_else(|p|p.into_inner());
 match read_all(&file()){Ok(d)=>{let m=user_map(&d,&user.username);Json(json!({"integrations":KINDS.iter().map(|k|m.get(*k).map(|s|public(k,s)).unwrap_or_else(||json!({"kind":k,"url":"","username":"","params":{},"hasSecret":false,"configured":false}))).collect::<Vec<_>>()})).into_response()}Err(e)=>err(StatusCode::INTERNAL_SERVER_ERROR,e)}
}
pub async fn put(Extension(user):Extension<SessionUser>,Path(kind):Path<String>,Json(input):Json<In>)->Response{
 let _g=LOCK.lock().unwrap_or_else(|p|p.into_inner());let f=file();
 let mut d=match read_all(&f){Ok(d)=>d,Err(e)=>return err(StatusCode::INTERNAL_SERVER_ERROR,e)};
 let mut m=user_map(&d,&user.username);
 let stored=match clean(&kind,&input,m.get(&kind)){Ok(s)=>s,Err(e)=>return err(StatusCode::BAD_REQUEST,e)};
 m.insert(kind.clone(),stored.clone());d.insert(user.username.clone(),serde_json::to_value(&m).unwrap());
 match write_all(&f,&d){Ok(())=>Json(public(&kind,&stored)).into_response(),Err(e)=>err(StatusCode::INSUFFICIENT_STORAGE,e)}
}
pub async fn delete(Extension(user):Extension<SessionUser>,Path(kind):Path<String>)->Response{
 if !KINDS.contains(&kind.as_str()){return err(StatusCode::BAD_REQUEST,"Integração desconhecida.")}
 let _g=LOCK.lock().unwrap_or_else(|p|p.into_inner());let f=file();
 let mut d=match read_all(&f){Ok(d)=>d,Err(e)=>return err(StatusCode::INTERNAL_SERVER_ERROR,e)};
 let mut m=user_map(&d,&user.username);m.remove(&kind);d.insert(user.username.clone(),serde_json::to_value(&m).unwrap());
 match write_all(&f,&d){Ok(())=>Json(json!({"status":"ok"})).into_response(),Err(e)=>err(StatusCode::INSUFFICIENT_STORAGE,e)}
}
pub async fn test(State(st):State<AppState>,Extension(user):Extension<SessionUser>,Path(kind):Path<String>,Json(input):Json<In>)->Response{
 let stored={
  let _g=LOCK.lock().unwrap_or_else(|p|p.into_inner());
  let d=match read_all(&file()){Ok(d)=>d,Err(e)=>return err(StatusCode::INTERNAL_SERVER_ERROR,e)};
  let m=user_map(&d,&user.username);
  if input.url.trim().is_empty(){match m.get(&kind){Some(s)=>s.clone(),None=>return err(StatusCode::BAD_REQUEST,"Configure a integração antes de testar.")}}
  else{match clean(&kind,&input,m.get(&kind)){Ok(s)=>s,Err(e)=>return err(StatusCode::BAD_REQUEST,e)}}
 };
 let mut req=st.http.get(&stored.url).timeout(Duration::from_secs(8));
 if !stored.secret.is_empty(){
  req=match kind.as_str(){
   "sonarr"|"radarr"|"immich"=>req.header("X-Api-Key",&stored.secret),
   "jellyfin"=>req.header("X-Emby-Token",&stored.secret),
   _=>req.header("Authorization",format!("Bearer {}",stored.secret)),
  };
 }
 match req.send().await{
  Ok(r)=>{let status=r.status();Json(json!({"ok":status.is_success()||status.as_u16()==401||status.as_u16()==403,"status":status.as_u16(),"message":if status.is_success(){"Respondeu."}else{"Respondeu; confira login/parâmetros."}})).into_response()}
  Err(e)=>Json(json!({"ok":false,"status":null,"message":format!("Não respondeu: {}",e.without_url())})).into_response()
 }
}
#[cfg(test)]mod tests{use super::*;#[test]fn segredo_nao_volta(){let s=Stored{url:"http://x".into(),username:"u".into(),secret:"segredo".into(),params:Default::default()};let v=public("jellyfin",&s);assert_eq!(v["hasSecret"],true);assert!(!v.to_string().contains("segredo"))}#[test]fn recusa_credencial_url(){let i=In{url:"http://u:p@host".into(),..Default::default()};assert!(clean("jellyfin",&i,None).is_err())}}
