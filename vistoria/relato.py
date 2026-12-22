"""Escreve o resultado no terminal, em Markdown e como anotações do GitHub."""

import html

from .promessas import Resultado


def _contagem(resultados: list[Resultado]) -> str:
    ruins = sum(not r.passou for r in resultados)
    return f"{len(resultados)} arquivo(s), {ruins} reprovado(s)"


def terminal(resultados: list[Resultado]) -> str:
    linhas = [_contagem(resultados)]
    for r in resultados:
        cumpridas = [nome for nome, problemas in r.promessas.items() if not problemas]
        if r.passou:
            linhas += ["", f"passou     {r.arquivo}", f"  cumpre: {', '.join(cumpridas)}"]
            continue
        linhas += ["", f"reprovado  {r.arquivo}"]
        for nome, problemas in r.promessas.items():
            for p in problemas:
                linhas.append(f"  {nome}: {p.resumo}")
                if p.causa:
                    linhas.append(f"    causa: {p.causa}")
                if p.regra:
                    linhas.append(f"    regra: {p.regra}")
        if cumpridas:
            linhas.append(f"  cumpre: {', '.join(cumpridas)}")
    return "\n".join(linhas)


def _md(texto: str) -> str:
    """Nome de arquivo e mensagem de erro vêm do PR: não podem virar HTML, link ou menção."""
    texto = html.escape(" ".join(texto.split()), quote=False)
    for sinal in "\\`*_[]|~":
        texto = texto.replace(sinal, f"&#{ord(sinal)};")
    return texto.replace("@", "@<!-- -->").replace("://", ":<!-- -->//")


def markdown(resultados: list[Resultado]) -> str:
    aprovado = all(r.passou for r in resultados)
    linhas = [
        f"### Vistoria: {'todas as promessas se sustentam' if aprovado else 'há promessa que não se sustenta'}",
        "", _contagem(resultados), "",
    ]
    for r in (r for r in resultados if not r.passou):
        linhas += [f"**{_md(r.arquivo)}**", ""]
        for nome, problemas in r.promessas.items():
            for p in problemas:
                linha = f"- {nome}: **{_md(p.resumo)}**"
                if p.causa:
                    linha += f"<br>{_md(p.causa[0].upper() + p.causa[1:])}."
                if p.regra:
                    linha += f"<br><sub>{_md(p.regra)}</sub>"
                linhas.append(linha)
        linhas.append("")
    linhas += ["| Arquivo | Cumpre | Não cumpre |", "|---|---|---|"]
    for r in resultados:
        sim = ", ".join(n for n, p in r.promessas.items() if not p) or "-"
        nao = ", ".join(n for n, p in r.promessas.items() if p) or "-"
        linhas.append(f"| {_md(r.arquivo)} | {sim} | {nao} |")
    return "\n".join(linhas) + "\n"


def anotacoes(resultados: list[Resultado]) -> str:
    def valor(texto: str) -> str:
        return texto.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")

    def campo(texto: str) -> str:
        return valor(texto).replace(":", "%3A").replace(",", "%2C")

    return "\n".join(
        f"::error file={campo(r.arquivo)},title={campo('Vistoria: ' + nome)}::"
        + valor(p.resumo + (f". Causa: {p.causa}" if p.causa else ""))
        for r in resultados for nome, problemas in r.promessas.items() for p in problemas
    )
