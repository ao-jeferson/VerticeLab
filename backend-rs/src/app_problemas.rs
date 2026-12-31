//! Por que o app parou, a partir do fim do log (app/app_problems.py). Parte pura: as regras e o guia.
//! A rota /api/apps/{name}/diagnostico (admin) lê só o Docker e o log; o Traefik e o aviso de
//! atualização ficam fora desta etapa, como a decisão do coordenador.

use regex::Regex;
use serde_json::{json, Value};
use std::sync::OnceLock;

fn regras() -> &'static [(&'static str, Regex, &'static str, &'static str, &'static [(&'static str, &'static str)])] {
    static REGRAS: OnceLock<Vec<(&'static str, Regex, &'static str, &'static str, &'static [(&'static str, &'static str)])>> = OnceLock::new();
    REGRAS.get_or_init(|| {
        let r = |p: &str| Regex::new(p).unwrap();
        vec![
            ("permissao", r("Permission denied|PermissionError|EACCES|Operation not permitted"),
             "O app não consegue gravar numa pasta de dados",
             "A pasta de dados pertence ao root ou a outro usuário, e o app roda com um usuário que não pode escrever nela.",
             &[("recriar", "Clique em Recriar. O painel entrega as pastas de dados ao usuário da imagem antes de subir o app de novo."),
               ("yaml", "Se o erro continuar, confira na aba YAML se a pasta montada é a que o app usa e se ela não está com :ro.")][..]),
            ("porta", r("address already in use|port is already allocated|Bind for .* failed"),
             "A porta do servidor já está em uso",
             "Outro app ou serviço já usa a porta publicada.",
             &[("formulario", "Na aba Formulário, escolha outra porta em Porta no servidor e publique de novo.")][..]),
            ("imagem", r("pull access denied|manifest unknown|repository does not exist|not found: manifest"),
             "A imagem não foi encontrada no registro",
             "O nome ou a tag da imagem está errado, ou a imagem é privada.",
             &[("formulario", "Corrija o campo Imagem Docker na aba Formulário."),
               ("yaml", "Ou corrija a linha image: na aba YAML.")][..]),
            ("variavel", r("variable .* is not set|is not set|required variable|defina [A-Za-z_]+"),
             "Falta uma variável obrigatória",
             "O arquivo pede um valor que não foi informado.",
             &[("formulario", "Preencha a variável em Variáveis, na aba Formulário, e publique de novo."),
               ("yaml", "Na aba YAML, o valor pode ser escrito direto em environment:. Para senhas, prefira a variável marcada como Senha.")][..]),
            ("senha", r("password authentication failed|FATAL: password|Access denied for user|authentication failed"),
             "O app não entrou no banco ou no serviço com a senha",
             "A senha que o app recebe não confere com a do banco. O banco guarda a senha da primeira instalação: trocar a variável depois não troca a senha dentro dele.",
             &[("formulario", "Confira a senha em Variáveis, na aba Formulário, e o nome do servidor do banco na documentação do app.")][..]),
            ("memoria", r("OOMKilled|Out of memory|exit(?:ed)? with code 137|Killed"),
             "O app foi encerrado por falta de memória",
             "O sistema encerrou o processo porque ele usou mais memória do que o servidor tinha livre.",
             &[("yaml", "Na aba YAML, reduza o uso do app (configurações dele) ou limite a memória com deploy.resources."),
               ("recriar", "Libere memória no servidor, depois clique em Recriar.")][..]),
            ("somente-leitura", r("Read-only file system"),
             "Uma pasta de dados está somente leitura",
             "O app tentou gravar numa pasta montada com :ro, ou o servidor a deixou só para leitura.",
             &[("yaml", "Na aba YAML, tire o :ro da linha da pasta de dados e clique em Recriar.")][..]),
            ("comando", r("executable file not found|OCI runtime create failed|exec: .* no such file"),
             "O comando de início não existe na imagem",
             "A linha command: não corresponde à imagem usada, ou a imagem mudou de versão.",
             &[("yaml", "Na aba YAML, corrija command: ou apague a linha para usar o padrão da imagem.")][..]),
        ]
        .into_iter()
        .map(|(id, re, t, why, passos)| (id, re, t, why, passos))
        .collect()
    })
}

const PARADOS: [&str; 4] = ["exited", "dead", "restarting", "created"];

/// Problemas achados no log (no máximo 3). Sem padrão conhecido e app parado, devolve o guia genérico.
pub fn diagnose(logs: &str, status: &str) -> Vec<Value> {
    let mut achados: Vec<Value> = regras()
        .iter()
        .filter(|(_, re, _, _, _)| re.is_match(logs))
        .map(|(id, _, titulo, why, passos)| {
            json!({"id": id, "titulo": titulo, "explicacao": why,
                   "passos": passos.iter().map(|(onde, texto)| json!({"onde": onde, "texto": texto})).collect::<Vec<_>>()})
        })
        .collect();
    if achados.is_empty() && PARADOS.contains(&status) {
        achados.push(json!({
            "id": "desconhecido",
            "titulo": "Causa não identificada",
            "explicacao": "O app parou e o log não mostra um erro conhecido.",
            "passos": [
                {"onde": "logs", "texto": "Veja o fim do log na aba Logs. A última linha costuma dizer o motivo."},
                {"onde": "yaml", "texto": "Se for preciso mudar o arquivo, edite a aba YAML na Loja, publique de novo e clique em Recriar."},
                {"onde": "recriar", "texto": "Ou clique em Recriar para subir o app de novo com o arquivo atual, depois de corrigir a causa."},
            ],
        }));
    }
    achados.truncate(3);
    achados
}

#[cfg(test)]
mod testes {
    use super::*;

    // Casos gerados pelo app/app_problems.py (diagnose) com os mesmos logs e estados.
    #[test]
    fn diagnostico_bate_com_o_python() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/app_problemas_casos.json")).unwrap();
        let mut falhas = Vec::new();
        for caso in f["casos"].as_array().unwrap() {
            let obtido = json!(diagnose(caso["logs"].as_str().unwrap(), caso["status"].as_str().unwrap()));
            if obtido != caso["resultado"] {
                falhas.push(format!("{}: obtido {obtido} / esperado {}", caso["titulo"], caso["resultado"]));
            }
        }
        assert!(falhas.is_empty(), "diagnóstico diferente do Python:\n{}", falhas.join("\n"));
    }
}
