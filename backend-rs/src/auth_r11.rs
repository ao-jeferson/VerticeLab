//! [R11] Preparo do segundo fator (TOTP) e dos códigos de recuperação, em Rust, com paridade
//! contra app/totp.py e app/auth.py. Lê o mesmo tests/fixtures/auth_r11_casos.json que
//! tests/test_auth_r11_parity.py.
//!
//! NÃO ESTÁ LIGADO: este módulo não é montado no roteador (main.rs) e nenhuma rota de
//! /api/auth/* passa por ele. O Python continua respondendo login, logout, /me, senha,
//! usuários, TOTP e recuperação. Ligar isto é um PR próprio, com paridade HTTP provada.

use hmac::{Hmac, Mac};
use sha1::Sha1;
use sha2::{Digest, Sha256};
use std::collections::HashMap;
use subtle::ConstantTimeEq;

/// Mesmo LOCK_WINDOW e LOCK_MAX_FAILURES de app/auth.py.
pub const JANELA_BLOQUEIO: f64 = 300.0;
pub const LIMITE_FALHAS: usize = 5;

/// Chave gravada em sessions.json: sha256 do token, em hex (como _key em app/auth.py).
pub fn chave_sessao(token: &str) -> String {
    Sha256::digest(token.as_bytes()).iter().map(|b| format!("{:02x}", b)).collect()
}

/// Sessões salvas: chave -> (usuário, expira em segundos). Só entram as válidas e não expiradas,
/// como _load_sessions. Entrada que não é [usuário, expira] é descartada.
pub fn carrega_sessoes(json: &str, agora: f64) -> HashMap<String, (String, f64)> {
    let mut saida = HashMap::new();
    let Ok(serde_json::Value::Object(itens)) = serde_json::from_str::<serde_json::Value>(json) else {
        return saida;
    };
    for (chave, item) in itens {
        let serde_json::Value::Array(par) = item else { continue };
        if par.len() != 2 {
            continue;
        }
        let (Some(usuario), Some(expira)) = (par[0].as_str(), par[1].as_f64()) else { continue };
        if expira > agora {
            saida.insert(chave, (usuario.to_string(), expira));
        }
    }
    saida
}

/// Usuário da sessão do token, se ainda não venceu. Mesma regra de user_from_token.
pub fn usuario_da_sessao(sessoes: &HashMap<String, (String, f64)>, token: &str, agora: f64) -> Option<String> {
    let (usuario, expira) = sessoes.get(&chave_sessao(token))?;
    (agora < *expira).then(|| usuario.clone())
}

/// Bloqueado se houver LIMITE_FALHAS falhas nos últimos JANELA_BLOQUEIO segundos (is_locked).
pub fn bloqueado(falhas: &[f64], agora: f64) -> bool {
    falhas.iter().filter(|t| agora - **t < JANELA_BLOQUEIO).count() >= LIMITE_FALHAS
}

pub const PERIODO: i64 = 30;
pub const DIGITOS: usize = 6;
/// Aceita o passo anterior e o seguinte, como WINDOW em app/totp.py.
const JANELA: i64 = 1;

/// Decodifica base32 sem preenchimento, sem diferenciar maiúsculas (como app/totp.py).
pub fn decodifica_base32(segredo: &str) -> Option<Vec<u8>> {
    const ALFABETO: &[u8] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
    let mut bits: u32 = 0;
    let mut quantos: u32 = 0;
    let mut saida = Vec::new();
    for c in segredo.bytes().filter(|b| *b != b'=') {
        let c = c.to_ascii_uppercase();
        let valor = ALFABETO.iter().position(|a| *a == c)? as u32;
        bits = (bits << 5) | valor;
        quantos += 5;
        if quantos >= 8 {
            quantos -= 8;
            saida.push(((bits >> quantos) & 0xFF) as u8);
        }
    }
    Some(saida)
}

/// Código de 6 dígitos do contador (RFC 4226, SHA-1). None se o segredo não for base32.
pub fn codigo_em(segredo: &str, contador: i64) -> Option<String> {
    let chave = decodifica_base32(segredo)?;
    let mut mac = Hmac::<Sha1>::new_from_slice(&chave).ok()?;
    mac.update(&(contador as u64).to_be_bytes());
    let digest = mac.finalize().into_bytes();
    let deslocamento = (digest[digest.len() - 1] & 0x0F) as usize;
    let valor = u32::from_be_bytes([
        digest[deslocamento],
        digest[deslocamento + 1],
        digest[deslocamento + 2],
        digest[deslocamento + 3],
    ]) & 0x7FFF_FFFF;
    let resto = valor % 10u32.pow(DIGITOS as u32);
    Some(format!("{:0width$}", resto, width = DIGITOS))
}

/// Contador que bateu, ou None. Contadores já usados (<= ultimo) são recusados (replay).
/// Mesma regra de app/totp.py:verify.
pub fn verifica(segredo: &str, codigo: &str, ultimo: i64, agora: i64) -> Option<i64> {
    let limpo: String = codigo.trim().chars().filter(|c| *c != ' ').collect();
    if limpo.len() != DIGITOS || !limpo.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    let base = agora.div_euclid(PERIODO);
    for contador in (base - JANELA)..=(base + JANELA) {
        if contador <= ultimo {
            continue;
        }
        let esperado = codigo_em(segredo, contador)?;
        if bool::from(esperado.as_bytes().ct_eq(limpo.as_bytes())) {
            return Some(contador);
        }
    }
    None
}

/// Mínimo da senha no Python (MIN_PASSWORD_LEN). Divergência com o Rust em uso (8): ver ressalvas do PR.
pub const MIN_SENHA_PYTHON: usize = 3;
const PAPEIS: [&str; 2] = ["admin", "user"];

fn nome_valido(usuario: &str) -> bool {
    let n = usuario.chars().count();
    (3..=32).contains(&n) && usuario.chars().all(|c| c.is_ascii_alphanumeric() || matches!(c, '.' | '_' | '-'))
}

/// Mesma ordem e mensagens de app/auth.py:change_password.
pub fn valida_troca_senha(atual_confere: bool, atual: &str, nova: &str, usuario: &str) -> Result<(), &'static str> {
    if !atual_confere {
        return Err("Senha atual incorreta.");
    }
    if nova.chars().count() < MIN_SENHA_PYTHON {
        return Err("A nova senha precisa ter pelo menos 3 caracteres.");
    }
    if nova == atual {
        return Err("A nova senha precisa ser diferente da atual.");
    }
    if nova.to_lowercase() == usuario.to_lowercase() {
        return Err("A senha não pode ser igual ao usuário.");
    }
    Ok(())
}

/// Mesma ordem e mensagens de app/auth.py:create_user. Note: aqui não há a regra "senha igual ao usuário".
pub fn valida_criacao(usuario: &str, senha: &str, papel: &str, idioma_ok: bool, ja_existe: bool) -> Result<(), &'static str> {
    let _ = idioma_ok; // checado por último, como check_language
    if !nome_valido(usuario) {
        return Err("Usuário: de 3 a 32 caracteres, letras, números, ponto, traço ou underline.");
    }
    if senha.chars().count() < MIN_SENHA_PYTHON {
        return Err("A senha precisa ter pelo menos 3 caracteres.");
    }
    if !PAPEIS.contains(&papel) {
        return Err("Papel inválido: use admin ou user.");
    }
    if ja_existe {
        return Err("Já existe um usuário com este nome.");
    }
    if !idioma_ok {
        return Err("Idioma não suportado.");
    }
    Ok(())
}

/// Mesma ordem de app/auth.py:delete_user. Devolve "nao_encontrado" quando o alvo não existe (KeyError).
pub fn valida_remocao(alvo: &str, ator: &str, alvo_existe: bool, alvo_admin: bool, admins_total: usize) -> Result<(), &'static str> {
    if alvo == ator {
        return Err("Você não pode remover a própria conta.");
    }
    if !alvo_existe {
        return Err("nao_encontrado");
    }
    if alvo_admin && admins_total <= 1 {
        return Err("Não é possível remover o último administrador.");
    }
    Ok(())
}

/// Limpeza ao remover conta: os widgets do dono saem (home_widgets.remove_owner).
pub fn tira_widgets_do_dono(mut widgets: serde_json::Value, dono: &str) -> serde_json::Value {
    if let Some(mapa) = widgets.as_object_mut() {
        mapa.remove(dono);
    }
    widgets
}

/// Limpeza ao remover conta: as imagens de fundo do dono saem do índice (wallpapers.remove).
pub fn tira_papeis_do_dono(mut indice: serde_json::Value, dono: &str) -> serde_json::Value {
    if let Some(mapa) = indice.as_object_mut() {
        mapa.retain(|_, v| v.get("owner").and_then(|o| o.as_str()) != Some(dono));
    }
    indice
}

/// Segundo fator de uma conta: segredo TOTP, último contador aceito e hashes dos códigos de recuperação.
/// Espelha o bloco "totp" de app/auth.py.
pub struct SegundoFator {
    pub segredo: String,
    pub ultimo: i64,
    pub recuperacao: Vec<String>,
}

/// Mesma regra de app/auth.py:check_second_factor. Código do app vale uma vez (contador); código de
/// recuperação vale uma vez (o hash sai da lista).
pub fn confere_segundo_fator(t: &mut SegundoFator, codigo: &str, agora: i64) -> bool {
    if let Some(contador) = verifica(&t.segredo, codigo, t.ultimo, agora) {
        t.ultimo = contador;
        return true;
    }
    let limpo = codigo.trim().to_lowercase();
    if limpo.is_empty() {
        return false;
    }
    if let Some(i) = t.recuperacao.iter().position(|h| crate::auth::verify_password(&limpo, h)) {
        t.recuperacao.remove(i);
        return true;
    }
    false
}

/// Mesma ordem e mensagens de app/auth.py:totp_confirm_setup (sem a gravação).
pub fn confirma_ativacao(pendente: Option<&str>, codigo: &str, agora: i64) -> Result<i64, &'static str> {
    let segredo = pendente.ok_or("Comece a configuração antes de confirmar o código.")?;
    verifica(segredo, codigo, -1, agora).ok_or("Código inválido. Confira o horário do celular e tente de novo.")
}

/// Mesma ordem de app/auth.py:totp_disable.
pub fn valida_desativacao(senha_confere: bool) -> Result<(), &'static str> {
    if senha_confere { Ok(()) } else { Err("Senha atual incorreta.") }
}

/// Token de primeira etapa do login (create_pending_login / take_pending_login).
pub struct Pendente {
    pub usuario: String,
    pub expira: f64,
    pub tentativas: usize,
}

pub const PENDENTE_TTL: f64 = 300.0;
pub const PENDENTE_MAX_TENTATIVAS: usize = 5;

/// Confere o código do app na primeira etapa. Vencido ou com 5 erros, o token some.
pub fn tenta_pendente(p: &mut Option<Pendente>, codigo: &str, agora: i64, t: &mut SegundoFator) -> Option<String> {
    let item = p.as_mut()?;
    if agora as f64 >= item.expira {
        *p = None;
        return None;
    }
    if confere_segundo_fator(t, codigo, agora) {
        return p.take().map(|x| x.usuario);
    }
    item.tentativas += 1;
    if item.tentativas >= PENDENTE_MAX_TENTATIVAS {
        *p = None;
    }
    None
}

/// Gera n códigos de recuperação (8 hex, traço, 8 hex) e devolve (texto, hash). Só o hash é guardado.
pub fn gera_recuperacao(n: usize) -> Vec<(String, String)> {
    use rand::{rngs::OsRng, RngCore};
    (0..n)
        .map(|_| {
            let mut b = [0u8; 8];
            OsRng.fill_bytes(&mut b);
            let texto: String = b.iter().map(|x| format!("{:02x}", x)).collect();
            let texto = format!("{}-{}", &texto[..8], &texto[8..]);
            let hash = crate::auth::hash_password(&texto);
            (texto, hash)
        })
        .collect()
}

/// Recuperação por código enviado (app/auth.py, request_recovery e confirm_recovery).
pub const RECUPERACAO_TTL: f64 = 900.0;
pub const RECUPERACAO_COOLDOWN: f64 = 60.0;
pub const RECUPERACAO_MAX_TENTATIVAS: usize = 5;

/// Código de recuperação em andamento: só o hash fica guardado.
pub struct Recuperacao {
    pub hash: String,
    pub expira: f64,
    pub tentativas: usize,
}

/// Canal de envio do código. Em produção vai para as notificações ligadas; nos testes é falso.
/// O texto com o código nunca vai para log nem para erro.
pub trait Envio {
    fn envia(&mut self, usuario: &str, texto: &str) -> bool;
}

/// Mesma regra de request_recovery, com o código já sorteado (o sorteio fica com o chamador).
/// Devolve o novo estado quando emite um código; None quando a conta não existe ou está em cooldown.
pub fn pede_recuperacao(existe: bool, agora: f64, atual: &Option<Recuperacao>, codigo: &str) -> Option<Recuperacao> {
    if !existe {
        return None;
    }
    if let Some(a) = atual {
        if a.expira - RECUPERACAO_TTL + RECUPERACAO_COOLDOWN > agora {
            return None;
        }
    }
    Some(Recuperacao {
        hash: crate::auth::hash_password(codigo),
        expira: agora + RECUPERACAO_TTL,
        tentativas: 0,
    })
}

/// Entrega o código pelo canal dado. Devolve se algum canal aceitou (como notify.send).
pub fn envia_codigo(envio: &mut dyn Envio, usuario: &str, codigo: &str) -> bool {
    let texto = format!("Código de recuperação do VerticeLab para {}: {}. Vale por 15 minutos.", usuario, codigo);
    envio.envia(usuario, &texto)
}

/// Mesma ordem e mensagens de confirm_recovery. Em sucesso, o chamador troca a senha e derruba as sessões.
pub fn confirma_recuperacao(
    usuario: &str,
    codigo: &str,
    nova: &str,
    existe: bool,
    agora: f64,
    rec: &mut Option<Recuperacao>,
) -> Result<(), &'static str> {
    const INVALIDO: &str = "Código inválido ou expirado. Peça um novo.";
    if nova.chars().count() < MIN_SENHA_PYTHON {
        return Err("A senha precisa ter pelo menos 3 caracteres.");
    }
    if nova.to_lowercase() == usuario.to_lowercase() {
        return Err("A senha não pode ser igual ao usuário.");
    }
    let Some(r) = rec.as_mut() else { return Err(INVALIDO) };
    if r.expira < agora {
        *rec = None;
        return Err(INVALIDO);
    }
    r.tentativas += 1;
    if r.tentativas > RECUPERACAO_MAX_TENTATIVAS {
        *rec = None;
        return Err("Muitas tentativas. Peça um novo código.");
    }
    if !crate::auth::verify_password(codigo.trim(), &r.hash) {
        return Err(INVALIDO);
    }
    if !existe {
        return Err(INVALIDO);
    }
    *rec = None;
    Ok(())
}

#[cfg(test)]
mod testes {
    use super::*;
    use serde_json::Value;

    fn casos() -> Value {
        serde_json::from_str(include_str!("../../tests/fixtures/auth_r11_casos.json")).unwrap()
    }

    #[test]
    fn totp_bate_com_o_python_nos_casos_do_fixture() {
        for caso in casos()["totp"].as_array().unwrap() {
            let nome = caso["nome"].as_str().unwrap();
            let got = verifica(
                caso["segredo"].as_str().unwrap(),
                caso["codigo"].as_str().unwrap(),
                caso["ultimo_contador"].as_i64().unwrap(),
                caso["agora"].as_i64().unwrap(),
            );
            let esperado = caso["esperado"].as_i64();
            assert_eq!(got, esperado, "caso {nome}");
        }
    }

    #[test]
    fn rfc6238_vetores_oficiais() {
        let segredo = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ";
        assert_eq!(codigo_em(segredo, 59 / 30).as_deref(), Some("287082"));
        assert_eq!(codigo_em(segredo, 1111111109 / 30).as_deref(), Some("081804"));
    }

    #[test]
    fn hash_do_python_e_aceito_pela_verificacao_de_senha_do_rust() {
        let senha = &casos()["senha"];
        let hash = senha["hash_python"].as_str().unwrap();
        assert!(crate::auth::verify_password(senha["senha"].as_str().unwrap(), hash));
        assert!(!crate::auth::verify_password(senha["errada"].as_str().unwrap(), hash));
    }

    #[test]
    fn sessao_e_bloqueio_batem_com_o_python() {
        let caso = &casos()["sessao"];
        let agora = caso["agora"].as_f64().unwrap();
        let carregadas = carrega_sessoes(&caso["arquivo"].to_string(), agora);
        let mut esperado: Vec<(String, String)> = caso["validas"]
            .as_object()
            .unwrap()
            .iter()
            .map(|(k, v)| (k.clone(), v.as_str().unwrap().to_string()))
            .collect();
        let mut obtido: Vec<(String, String)> = carregadas.iter().map(|(k, (u, _))| (k.clone(), u.clone())).collect();
        esperado.sort();
        obtido.sort();
        assert_eq!(obtido, esperado);
        for t in caso["tokens"].as_array().unwrap() {
            let got = usuario_da_sessao(&carregadas, t["token"].as_str().unwrap(), agora);
            assert_eq!(got.as_deref(), t["usuario"].as_str(), "token {}", t["token"]);
        }
        for c in casos()["bloqueio"].as_array().unwrap() {
            let agora = c["agora"].as_f64().unwrap();
            let falhas: Vec<f64> = c["falhas_segundos_atras"].as_array().unwrap().iter()
                .map(|s| agora - s.as_f64().unwrap()).collect();
            assert_eq!(bloqueado(&falhas, agora), c["bloqueado"].as_bool().unwrap(), "caso {}", c["nome"]);
        }
    }

    #[test]
    fn usuarios_batem_com_o_python() {
        let u = &casos()["usuarios"];
        assert_eq!(u["minimo_senha"].as_u64().unwrap() as usize, MIN_SENHA_PYTHON);
        for c in u["troca_senha"].as_array().unwrap() {
            let got = valida_troca_senha(c["atual_confere"].as_bool().unwrap(), c["atual"].as_str().unwrap(),
                c["nova"].as_str().unwrap(), c["usuario"].as_str().unwrap());
            let msg = got.err().map(str::to_string).unwrap_or_else(|| "ok".into());
            assert_eq!(msg, c["mensagem"].as_str().unwrap(), "troca {}", c["nome"]);
        }
        for c in u["criacao"].as_array().unwrap() {
            let idioma_ok = ["en", "pt-BR", "es"].contains(&c["idioma"].as_str().unwrap());
            // "repetido" é o único nome que já existe no caso base (jef).
            let ja = c["usuario"].as_str().unwrap() == "jef";
            let got = valida_criacao(c["usuario"].as_str().unwrap(), c["senha"].as_str().unwrap(),
                c["papel"].as_str().unwrap(), idioma_ok, ja);
            let msg = got.err().map(str::to_string).unwrap_or_else(|| "ok".into());
            assert_eq!(msg, c["mensagem"].as_str().unwrap(), "criação {}", c["nome"]);
        }
        for c in u["remocao"].as_array().unwrap() {
            let contas = c["contas"].as_object().unwrap();
            let alvo = c["alvo"].as_str().unwrap();
            let alvo_admin = contas.get(alvo).is_some_and(|x| x["papel"] == "admin");
            let admins = contas.values().filter(|x| x["papel"] == "admin").count();
            let got = valida_remocao(alvo, c["ator"].as_str().unwrap(), contas.contains_key(alvo), alvo_admin, admins);
            let msg = got.err().map(str::to_string).unwrap_or_else(|| "ok".into());
            assert_eq!(msg, c["mensagem"].as_str().unwrap(), "remoção {}", c["nome"]);
        }
        let l = &u["limpeza"];
        assert_eq!(tira_widgets_do_dono(l["widgets"].clone(), "ana"), l["widgets_depois_de_remover_ana"]);
        assert_eq!(tira_papeis_do_dono(l["papeis_de_parede"].clone(), "ana"), l["papeis_depois_de_remover_ana"]);
    }

    #[test]
    fn segundo_fator_bate_com_o_python() {
        let t = &casos()["segundo_fator"];
        let agora = t["consumo"]["agora"].as_f64().unwrap() as i64;
        for c in t["ativacao"].as_array().unwrap() {
            let pendente = c["extra"].get("totp_pending").and_then(|v| v.as_str());
            let got = confirma_ativacao(pendente, c["codigo"].as_str().unwrap(), c["agora"].as_f64().unwrap() as i64);
            let msg = got.map(|_| "ok".to_string()).unwrap_or_else(|e| e.to_string());
            assert_eq!(msg, c["mensagem"].as_str().unwrap(), "ativação {}", c["nome"]);
        }
        let mut conta = SegundoFator {
            segredo: "JBSWY3DPEHPK3PXP".into(),
            ultimo: -1,
            recuperacao: t["consumo"]["hashes"].as_array().unwrap().iter().map(|h| h.as_str().unwrap().to_string()).collect(),
        };
        for passo in t["consumo"]["passos"].as_array().unwrap() {
            let got = confere_segundo_fator(&mut conta, passo["codigo"].as_str().unwrap(), agora);
            assert_eq!(got, passo["aceito"].as_bool().unwrap(), "passo {}", passo["nome"]);
        }
        assert_eq!(valida_desativacao(false).err(), Some("Senha atual incorreta."));
        assert!(valida_desativacao(true).is_ok());
        let p = &t["pendente"];
        let base_agora = p["agora"].as_f64().unwrap() as i64;
        let mut conta = SegundoFator { segredo: "JBSWY3DPEHPK3PXP".into(), ultimo: -1, recuperacao: vec![] };
        let codigo_certo = codigo_em("JBSWY3DPEHPK3PXP", base_agora / 30).unwrap();
        let mut pend = Some(Pendente { usuario: "jef".into(), expira: base_agora as f64 + PENDENTE_TTL, tentativas: 0 });
        for _ in 0..4 {
            assert!(tenta_pendente(&mut pend, "000000", base_agora, &mut conta).is_none());
        }
        assert_eq!(tenta_pendente(&mut pend, &codigo_certo, base_agora, &mut conta).as_deref(), Some("jef"));
        let mut conta = SegundoFator { segredo: "JBSWY3DPEHPK3PXP".into(), ultimo: -1, recuperacao: vec![] };
        let mut pend = Some(Pendente { usuario: "jef".into(), expira: base_agora as f64 + PENDENTE_TTL, tentativas: 0 });
        for _ in 0..5 {
            tenta_pendente(&mut pend, "000000", base_agora, &mut conta);
        }
        assert!(tenta_pendente(&mut pend, &codigo_certo, base_agora, &mut conta).is_none());
        let mut conta = SegundoFator { segredo: "JBSWY3DPEHPK3PXP".into(), ultimo: -1, recuperacao: vec![] };
        let mut pend = Some(Pendente { usuario: "jef".into(), expira: base_agora as f64 + PENDENTE_TTL, tentativas: 0 });
        assert!(tenta_pendente(&mut pend, &codigo_certo, base_agora + 301, &mut conta).is_none());
    }

    #[test]
    fn recuperacao_gerada_tem_formato_e_confere_pelo_hash() {
        let codigos = gera_recuperacao(8);
        assert_eq!(codigos.len(), 8);
        for (texto, hash) in &codigos {
            assert_eq!(texto.len(), 17);
            assert_eq!(texto.as_bytes()[8], b'-');
            assert!(crate::auth::verify_password(texto, hash));
        }
    }

    struct EnvioFalso {
        enviados: Vec<(String, String)>,
        aceita: bool,
    }

    impl Envio for EnvioFalso {
        fn envia(&mut self, usuario: &str, texto: &str) -> bool {
            self.enviados.push((usuario.to_string(), texto.to_string()));
            self.aceita
        }
    }

    #[test]
    fn recuperacao_bate_com_o_python() {
        let r = &casos()["recuperacao"];
        let agora = r["agora"].as_f64().unwrap();
        let codigo = r["codigo"].as_str().unwrap();
        let mut atual: Option<Recuperacao> = None;
        for p in r["pedido"].as_array().unwrap() {
            let existe = p["nome"] != "usuario_inexistente";
            let t = agora + p["agora_s"].as_f64().unwrap();
            let novo = pede_recuperacao(existe, t, &atual, codigo);
            assert_eq!(novo.is_some(), p["gera"].as_bool().unwrap(), "pedido {}", p["nome"]);
            if novo.is_some() {
                atual = novo;
            }
        }
        for c in r["confirmacao"].as_array().unwrap() {
            if let Some(m) = c.get("mensagens") {
                // seis tentativas, em sequência, com o certo por último
                let mut rec = pede_recuperacao(true, agora, &None, codigo);
                let mut msgs = Vec::new();
                for _ in 0..5 {
                    msgs.push(confirma_recuperacao("jef", "000000", "nova-senha-r11", true, agora, &mut rec).err().unwrap_or("ok").to_string());
                }
                msgs.push(confirma_recuperacao("jef", codigo, "nova-senha-r11", true, agora, &mut rec).err().unwrap_or("ok").to_string());
                let esperado: Vec<String> = m.as_array().unwrap().iter().map(|x| x.as_str().unwrap().to_string()).collect();
                assert_eq!(msgs, esperado);
                continue;
            }
            let mut rec = pede_recuperacao(true, agora, &None, codigo);
            let t = agora + c["atraso_s"].as_f64().unwrap();
            let got = confirma_recuperacao("jef", c["codigo"].as_str().unwrap(), c["nova"].as_str().unwrap(),
                c["conta_existe"].as_bool().unwrap(), t, &mut rec);
            let msg = got.err().unwrap_or("ok");
            assert_eq!(msg, c["mensagem"].as_str().unwrap(), "confirmação {}", c["nome"]);
        }
    }

    #[test]
    fn codigo_enviado_so_vai_ao_canal_e_nunca_aparece_em_erro() {
        let mut envio = EnvioFalso { enviados: vec![], aceita: true };
        assert!(envia_codigo(&mut envio, "jef", "123456"));
        assert_eq!(envio.enviados.len(), 1);
        assert!(envio.enviados[0].1.contains("123456"));
        let mut rec = pede_recuperacao(true, 1_700_000_000.0, &None, "123456");
        let erro = confirma_recuperacao("jef", "000000", "nova-senha-r11", true, 1_700_000_000.0, &mut rec).err().unwrap();
        assert!(!erro.contains("123456"));
        let mut sem_canal = EnvioFalso { enviados: vec![], aceita: false };
        assert!(!envia_codigo(&mut sem_canal, "jef", "123456"));
    }

    #[test]
    fn nao_esta_montado_no_roteador() {
        // Guarda: enquanto o PR de ligação não existir, nenhuma rota de auth pode aparecer aqui.
        let main = include_str!("main.rs");
        assert!(!main.contains("auth_r11::"));
        // /api/auth/me + recover + password estão montados (R11, paridade HTTP provada). As demais rotas seguem no Python.
        let montadas: Vec<&str> = main.match_indices(".route(\"/api/auth/").map(|(i, _)| &main[i..i + 40]).collect();
        assert!(montadas.iter().all(|m| {
            m.starts_with(".route(\"/api/auth/me\"")
                || m.starts_with(".route(\"/api/auth/recover/request\"")
                || m.starts_with(".route(\"/api/auth/recover/confirm\"")
                || m.starts_with(".route(\"/api/auth/password\"")
        }), "rota de auth montada: {:?}", montadas);
    }
}
