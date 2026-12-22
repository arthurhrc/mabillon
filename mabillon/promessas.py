"""Lê as promessas ("padrão glob: promessa, promessa") e acha os arquivos."""

import glob
from dataclasses import dataclass, field
from pathlib import Path

PDFA = {f"pdfa-{n}": n for n in "1a 1b 2a 2b 2u 3a 3b 3u 4 4e 4f".split()}
PDFUA = {"pdfua-1": "ua1", "pdfua-2": "ua2"}
PERFIS = PDFA | PDFUA
ASSINATURA = ("assinatura", "assinatura-confiavel")
TODAS = ("abre", "texto", "fontes", *ASSINATURA, *PERFIS)


class ErroDeUso(Exception):
    """A verificação não pôde ser feita. Não diz nada sobre o PDF."""


@dataclass
class Problema:
    """Uma promessa quebrada, explicada para quem não conhece a norma."""

    resumo: str
    causa: str = ""
    regra: str = ""


@dataclass
class Resultado:
    arquivo: str
    # promessa -> problemas; lista vazia significa promessa cumprida
    promessas: dict[str, list[Problema]] = field(default_factory=dict)

    @property
    def passou(self) -> bool:
        return not any(self.promessas.values())


def curto(erro: Exception) -> str:
    return " ".join(f"{type(erro).__name__}: {erro}".split())[:200]


def ler(texto: str) -> list[tuple[str, list[str]]]:
    lidas = []
    for linha in texto.splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#"):
            continue
        # o último ":" separa, para aceitar caminhos como C:\saida\*.pdf
        padrao, _, lista = linha.rpartition(":")
        nomes = [n.strip().lower() for n in lista.split(",") if n.strip()]
        if not padrao.strip() or not nomes:
            raise ErroDeUso(f'não entendi "{linha}". Use "pasta/*.pdf: assinatura, pdfa-2b"')
        for nome in nomes:
            if nome not in TODAS:
                raise ErroDeUso(f'promessa desconhecida "{nome}". Existem: {", ".join(TODAS)}')
        lidas.append((padrao.strip(), nomes))
    if not lidas:
        raise ErroDeUso("nenhuma promessa informada")
    return lidas


def achar(lidas: list[tuple[str, list[str]]]) -> tuple[dict[str, list[str]], list[str]]:
    """Devolve {arquivo: promessas} e os padrões que não acharam nada."""
    arquivos: dict[str, list[str]] = {}
    vazios = []
    for padrao, nomes in lidas:
        if Path(padrao).is_file():
            achados = [padrao]
        else:
            achados = sorted(a for a in glob.glob(padrao, recursive=True) if Path(a).is_file())
        if not achados:
            vazios.append(padrao)
        for achado in achados:
            promessas = arquivos.setdefault(Path(achado).as_posix(), ["abre"])
            promessas.extend(n for n in nomes if n not in promessas)
    return arquivos, vazios
