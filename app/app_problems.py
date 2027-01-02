"""Explica por que um app parou, a partir do fim do log do container, e diz onde a pessoa mexe.

Cada passo indica o lugar: `formulario` (Loja, aba Formulário), `yaml` (Loja, aba YAML) ou
`recriar` (botão Recriar do painel do app). Não executa nada e não altera o app.
"""
from __future__ import annotations
import re

FORMULARIO, YAML, RECRIAR = "formulario", "yaml", "recriar"

# (id, padrão no log, título, explicação, passos (onde, texto)). A ordem decide a prioridade.
RULES = (
    ("permissao", re.compile(r"Permission denied|PermissionError|EACCES|Operation not permitted"),
     "O app não consegue gravar numa pasta de dados",
     "A pasta de dados pertence ao root ou a outro usuário, e o app roda com um usuário que não pode escrever nela.",
     ((RECRIAR, "Clique em Recriar. O painel entrega as pastas de dados ao usuário da imagem antes de subir o app de novo."),
      (YAML, "Se o erro continuar, confira na aba YAML se a pasta montada é a que o app usa e se ela não está com :ro."))),
    ("porta", re.compile(r"address already in use|port is already allocated|Bind for .* failed"),
     "A porta do servidor já está em uso",
     "Outro app ou serviço já usa a porta publicada.",
     ((FORMULARIO, "Na aba Formulário, escolha outra porta em Porta no servidor e publique de novo."),)),
    ("imagem", re.compile(r"pull access denied|manifest unknown|repository does not exist|not found: manifest"),
     "A imagem não foi encontrada no registro",
     "O nome ou a tag da imagem está errado, ou a imagem é privada.",
     ((FORMULARIO, "Corrija o campo Imagem Docker na aba Formulário."),
      (YAML, "Ou corrija a linha image: na aba YAML."))),
    ("variavel", re.compile(r"variable .* is not set|is not set|required variable|defina [A-Za-z_]+"),
     "Falta uma variável obrigatória",
     "O arquivo pede um valor que não foi informado.",
     ((FORMULARIO, "Preencha a variável em Variáveis, na aba Formulário, e publique de novo."),
      (YAML, "Na aba YAML, o valor pode ser escrito direto em environment:. Para senhas, prefira a variável marcada como Senha."))),
    ("senha", re.compile(r"password authentication failed|FATAL: password|Access denied for user|authentication failed"),
     "O app não entrou no banco ou no serviço com a senha",
     "A senha que o app recebe não confere com a do banco. O banco guarda a senha da primeira instalação: trocar a variável depois não troca a senha dentro dele.",
     ((FORMULARIO, "Confira a senha em Variáveis, na aba Formulário, e o nome do servidor do banco na documentação do app."),)),
    ("memoria", re.compile(r"OOMKilled|Out of memory|exit(?:ed)? with code 137|Killed"),
     "O app foi encerrado por falta de memória",
     "O sistema encerrou o processo porque ele usou mais memória do que o servidor tinha livre.",
     ((YAML, "Na aba YAML, reduza o uso do app (configurações dele) ou limite a memória com deploy.resources."),
      (RECRIAR, "Libere memória no servidor, depois clique em Recriar."))),
    ("somente-leitura", re.compile(r"Read-only file system"),
     "Uma pasta de dados está somente leitura",
     "O app tentou gravar numa pasta montada com :ro, ou o servidor a deixou só para leitura.",
     ((YAML, "Na aba YAML, tire o :ro da linha da pasta de dados e clique em Recriar."),)),
    ("comando", re.compile(r"executable file not found|OCI runtime create failed|exec: .* no such file"),
     "O comando de início não existe na imagem",
     "A linha command: não corresponde à imagem usada, ou a imagem mudou de versão.",
     ((YAML, "Na aba YAML, corrija command: ou apague a linha para usar o padrão da imagem."),)),
)

FALLBACK = {
    "id": "desconhecido",
    "titulo": "Causa não identificada",
    "explicacao": "O app parou e o log não mostra um erro conhecido.",
    "passos": [
        {"onde": "logs", "texto": "Veja o fim do log na aba Logs. A última linha costuma dizer o motivo."},
        {"onde": YAML, "texto": "Se for preciso mudar o arquivo, edite a aba YAML na Loja, publique de novo e clique em Recriar."},
        {"onde": RECRIAR, "texto": "Ou clique em Recriar para subir o app de novo com o arquivo atual, depois de corrigir a causa."},
    ],
}

STOPPED = ("exited", "dead", "restarting", "created")


def diagnose(logs: str, status: str) -> list[dict]:
    """Problemas encontrados no log. Sem padrão conhecido, e o app parado, devolve um guia genérico."""
    found = [
        {"id": rid, "titulo": titulo, "explicacao": why, "passos": [{"onde": where, "texto": text} for where, text in steps]}
        for rid, pattern, titulo, why, steps in RULES
        if pattern.search(logs)
    ]
    if not found and status in STOPPED:
        found = [FALLBACK]
    return found[:3]
