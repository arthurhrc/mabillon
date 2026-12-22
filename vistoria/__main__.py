"""Linha de comando. Sai com 0 se tudo passou, 1 se algo reprovou e 2 se houve erro."""

import argparse
import os
import sys
from pathlib import Path

from . import assinatura, comentario, estrutura, relato, verapdf
from .promessas import ASSINATURA, PERFIS, ErroDeUso, Problema, Resultado, achar, ler


def vistoriar(texto: str, raizes: list[str] = ()) -> list[Resultado]:
    lidas = ler(texto)
    if any("assinatura-confiavel" in nomes for _, nomes in lidas) and not raizes:
        raise ErroDeUso("assinatura-confiavel precisa de pelo menos um certificado em raizes")
    certificados = assinatura.ler_raizes(raizes)
    arquivos, vazios = achar(lidas)

    resultados = []
    pedidos: dict[str, list[str]] = {}
    for arquivo, promessas in arquivos.items():
        resultado = Resultado(arquivo, estrutura.verificar(arquivo, promessas))
        resultados.append(resultado)
        # cada ferramenta dá seu veredito, mesmo que outra já tenha reprovado
        if any(p in ASSINATURA for p in promessas):
            resultado.promessas |= assinatura.verificar(arquivo, promessas, certificados)
        for promessa in promessas:
            if promessa in PERFIS:
                pedidos.setdefault(promessa, []).append(arquivo)
    if pedidos:
        achados = verapdf.verificar(pedidos)
        for resultado in resultados:
            resultado.promessas |= achados.get(resultado.arquivo, {})
    for padrao in vazios:
        # um padrão vazio costuma ser um gerador que não rodou: não pode passar calado
        resultados.append(Resultado(padrao, {"abre": [Problema(
            "nenhum arquivo encontrado",
            "o caminho está errado, ou o PDF não foi gerado antes desta verificação",
        )]}))
    return resultados


def main() -> int:
    for saida in (sys.stdout, sys.stderr):
        saida.reconfigure(encoding="utf-8")
    opcoes = argparse.ArgumentParser(
        prog="vistoria", description="Confere se um PDF cumpre o que promete."
    )
    opcoes.add_argument("promessas", nargs="*", help='"pasta/*.pdf: assinatura, pdfa-2b"')
    opcoes.add_argument("--raizes", nargs="+", default=[], metavar="PEM",
                        help="certificados raiz aceitos em assinatura-confiavel")
    opcoes.add_argument("--resumo", metavar="ARQUIVO", help="grava o resultado em Markdown")
    argumentos = opcoes.parse_args()

    na_action = os.environ.get("VISTORIA_ACTION") == "1"
    texto, raizes = "\n".join(argumentos.promessas), argumentos.raizes
    if na_action:
        texto = os.environ.get("VISTORIA_PROMESSAS", "")
        raizes = [r.strip() for r in os.environ.get("VISTORIA_RAIZES", "").splitlines() if r.strip()]
    try:
        resultados = vistoriar(texto, raizes)
    except ErroDeUso as erro:
        print(f"::error title=Vistoria::{erro}" if na_action else f"erro: {erro}",
              file=sys.stdout if na_action else sys.stderr)
        return 2

    print(relato.terminal(resultados))
    resumo = relato.markdown(resultados)
    if argumentos.resumo:
        Path(argumentos.resumo).write_text(resumo, encoding="utf-8")
    if na_action:
        print(relato.anotacoes(resultados))
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as arquivo:
            arquivo.write(resumo)
        if os.environ.get("VISTORIA_COMENTAR") == "true":
            aviso = comentario.publicar(resumo)
            if aviso:
                print(f"::warning title=Vistoria::{aviso}")
    return 0 if all(r.passou for r in resultados) else 1


if __name__ == "__main__":
    sys.exit(main())
