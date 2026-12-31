"""Leitura da saída de git log para a lista de commits de um app (sem dependências, para teste direto)."""


def parse_commits(out: str) -> list[dict]:
    """Linhas de git log no formato %h|%cI|%an|%s viram a lista de commits (sem as linhas fora do formato)."""
    commits = []
    for line in out.splitlines():
        parts = line.split("|", 3)
        if len(parts) == 4:
            commits.append({"hash": parts[0], "date": parts[1], "author": parts[2], "message": parts[3]})
    return commits
