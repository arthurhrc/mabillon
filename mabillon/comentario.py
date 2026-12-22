"""Mantém um único comentário do Mabillon no PR, atualizado a cada execução."""

import json
import os
import urllib.request

LIMITE = 60000  # o GitHub recusa comentários acima de 65536 caracteres


def publicar(texto: str) -> str | None:
    """Devolve um aviso quando não deu para comentar. Isso nunca muda o veredito."""
    try:
        with open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8") as arquivo:
            numero = json.load(arquivo).get("pull_request", {}).get("number")
        if not numero:
            return None
        marca = f"<!-- mabillon {os.environ['GITHUB_WORKFLOW']} / {os.environ['GITHUB_JOB']} -->"
        if len(texto) > LIMITE:
            texto = texto[:LIMITE].rpartition("\n")[0] + "\n\nResumo cortado. O completo está na execução."
        corpo = {"body": f"{marca}\n{texto}"}
        repositorio = f"/repos/{os.environ['GITHUB_REPOSITORY']}/issues"
        for pagina in range(1, 31):
            comentarios = _api("GET", f"{repositorio}/{numero}/comments?per_page=100&page={pagina}")
            for comentario in comentarios:
                if comentario["user"]["type"] == "Bot" and comentario["body"].startswith(marca):
                    _api("PATCH", f"{repositorio}/comments/{comentario['id']}", corpo)
                    return None
            if len(comentarios) < 100:
                break
        _api("POST", f"{repositorio}/{numero}/comments", corpo)
        return None
    except (OSError, KeyError, ValueError) as erro:
        return f"não consegui comentar no PR ({erro}). O job precisa de pull-requests: write"


def _api(metodo: str, rota: str, corpo: dict | None = None):
    pedido = urllib.request.Request(
        os.environ.get("GITHUB_API_URL", "https://api.github.com") + rota,
        method=metodo,
        data=json.dumps(corpo).encode() if corpo else None,
        headers={
            "Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(pedido, timeout=30) as resposta:
        return json.load(resposta)
