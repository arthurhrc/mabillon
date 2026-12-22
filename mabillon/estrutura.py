"""Verificações básicas com pypdf: abre, tem páginas, texto e fontes."""

import logging

from pypdf import PdfReader
from pypdf.generic import DictionaryObject

from .promessas import Problema, curto

logging.getLogger("pypdf").setLevel(logging.CRITICAL)


def verificar(caminho: str, promessas: list[str]) -> dict[str, list[Problema]]:
    try:
        leitor = PdfReader(caminho)
        if leitor.is_encrypted and not leitor.decrypt(""):
            return _fechado(promessas, Problema("o arquivo pede senha para abrir"))
        paginas = list(leitor.pages)
    except Exception as erro:  # um PDF quebrado pode falhar de qualquer jeito
        return _fechado(
            promessas, Problema("o arquivo não abre como PDF", regra=f"pypdf: {curto(erro)}")
        )
    if not paginas:
        return _fechado(promessas, Problema("o arquivo abre, mas não tem nenhuma página"))

    resultado: dict[str, list[Problema]] = {"abre": []}
    for nome, funcao in (("texto", _texto), ("fontes", _fontes)):
        if nome in promessas:
            try:
                resultado[nome] = funcao(paginas)
            except Exception as erro:
                resultado[nome] = [
                    Problema("o conteúdo das páginas não pôde ser lido", regra=f"pypdf: {curto(erro)}")
                ]
    return resultado


def _fechado(promessas: list[str], motivo: Problema) -> dict[str, list[Problema]]:
    resto = {n: [Problema("não foi possível conferir")] for n in ("texto", "fontes") if n in promessas}
    return {"abre": [motivo], **resto}


def _texto(paginas) -> list[Problema]:
    if any((pagina.extract_text() or "").strip() for pagina in paginas):
        return []
    return [Problema(
        "não há texto para copiar, buscar ou ler em voz alta",
        "as páginas só têm imagem ou desenho, ou as letras viraram contorno",
    )]


def _fontes(paginas) -> list[Problema]:
    faltando: dict[str, int] = {}
    for numero, pagina in enumerate(paginas, 1):
        for nome in _sem_programa(pagina.get("/Resources"), []):
            faltando.setdefault(nome, numero)
    return [
        Problema(
            f'a fonte "{nome}" não está dentro do arquivo (página {numero})',
            "cada computador vai trocar por outra fonte, e o texto pode mudar de largura ou sumir",
        )
        for nome, numero in faltando.items()
    ]


def _sem_programa(recursos, caminho: list):
    """Nomes das fontes sem programa embutido, entrando também nos formulários."""
    recursos = _objeto(recursos)
    # um formulário pode apontar para si mesmo
    if not isinstance(recursos, DictionaryObject) or any(r is recursos for r in caminho):
        return
    for fonte in (_objeto(recursos.get("/Font")) or {}).values():
        fonte = _objeto(fonte)
        if fonte.get("/Subtype") == "/Type3":  # os desenhos já ficam no próprio PDF
            continue
        base = fonte
        if fonte.get("/Subtype") == "/Type0":
            base = _objeto(_objeto(fonte["/DescendantFonts"])[0])
        descritor = _objeto(base.get("/FontDescriptor")) or {}
        if not any(chave in descritor for chave in ("/FontFile", "/FontFile2", "/FontFile3")):
            yield str(fonte.get("/BaseFont", "sem nome")).lstrip("/")
    for externo in (_objeto(recursos.get("/XObject")) or {}).values():
        externo = _objeto(externo)
        if externo.get("/Subtype") == "/Form":
            yield from _sem_programa(externo.get("/Resources"), [*caminho, recursos])


def _objeto(valor):
    return valor.get_object() if hasattr(valor, "get_object") else valor
