"""Confere assinaturas com pyHanko e explica a causa quando falham."""

import hashlib
import logging
import warnings
from pathlib import Path

with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    from pyhanko.keys import load_certs_from_pemder
    from pyhanko.pdf_utils.reader import PdfFileReader
    from pyhanko.sign.diff_analysis import ModificationLevel
    from pyhanko.sign.validation import validate_pdf_signature
    from pyhanko.sign.validation.status import SignatureCoverageLevel
    from pyhanko_certvalidator import ValidationContext

from .promessas import ErroDeUso, Problema, curto

for _nome in ("pyhanko", "pyhanko_certvalidator"):
    logging.getLogger(_nome).setLevel(logging.CRITICAL)


def ler_raizes(caminhos: list[str]) -> list:
    raizes = []
    for caminho in caminhos:
        try:
            raizes.extend(load_certs_from_pemder([caminho]))
        except Exception as erro:
            raise ErroDeUso(f'não consegui ler o certificado raiz "{caminho}": {erro}') from erro
    return raizes


def verificar(caminho: str, promessas: list[str], raizes: list) -> dict[str, list[Problema]]:
    integridade, confianca = _verificar(caminho, raizes)
    resultado = {}
    if "assinatura" in promessas:
        resultado["assinatura"] = integridade
    if "assinatura-confiavel" in promessas:
        # a promessa maior inclui a menor: cadeia boa não salva assinatura quebrada
        resultado["assinatura-confiavel"] = integridade + confianca
    return resultado


def _verificar(caminho: str, raizes: list) -> tuple[list[Problema], list[Problema]]:
    dados = Path(caminho).read_bytes()
    with open(caminho, "rb") as arquivo:
        try:
            leitor = PdfFileReader(arquivo)
            if leitor.encrypted:
                leitor.decrypt(b"")
            assinaturas = leitor.embedded_regular_signatures
        except Exception as erro:
            return [Problema(
                "não foi possível ler a assinatura",
                "o arquivo ou a assinatura não segue o formato esperado",
                f"pyHanko: {curto(erro)}",
            )], []
        if not assinaturas:
            return [Problema("o arquivo não tem assinatura digital")], []

        ultima = max(assinaturas, key=lambda a: a.signed_revision)
        integridade: list[Problema] = []
        confianca: list[Problema] = []
        for assinatura in assinaturas:
            quebras, cadeia = _uma(assinatura, assinatura is ultima, dados, raizes)
            if len(assinaturas) > 1:
                for problema in quebras + cadeia:
                    problema.resumo = f'assinatura "{assinatura.field_name}": {problema.resumo}'
            integridade += quebras
            confianca += cadeia
        return integridade, confianca


def _uma(assinatura, ultima: bool, dados: bytes, raizes: list):
    intervalo = [int(n) for n in assinatura.byte_range]
    problemas = _intervalo(intervalo, dados)
    try:
        estado = validate_pdf_signature(
            assinatura, ValidationContext(trust_roots=raizes, allow_fetching=False)
        )
    except Exception as erro:
        problemas.append(Problema(
            "a assinatura não pôde ser validada", regra=f"pyHanko: {curto(erro)}"
        ))
        return problemas, []

    if not estado.intact:
        problemas.append(Problema(
            "a assinatura não corresponde ao conteúdo do arquivo",
            _por_que_difere(assinatura, intervalo, dados),
            "pyHanko: intact=False",
        ))
    elif not estado.valid:
        problemas.append(Problema(
            "a assinatura não foi feita com a chave do certificado que a acompanha",
            "a conta criptográfica não fecha com a chave pública do assinante",
            "pyHanko: valid=False",
        ))

    if not problemas:
        problemas += _cobertura(estado, ultima)
    return problemas, [] if estado.trusted else [_cadeia(assinatura, estado)]


def _intervalo(intervalo: list[int], dados: bytes) -> list[Problema]:
    """Confere o /ByteRange direto nos bytes, sem depender de quem o escreveu."""
    if len(intervalo) != 4 or intervalo[0] != 0 or min(intervalo) < 0:
        return [Problema(
            "a assinatura não cobre o arquivo de forma contínua",
            "o /ByteRange deveria ter dois trechos, começando no início do arquivo",
            f"/ByteRange {intervalo}",
        )]
    fim, volta = intervalo[1], intervalo[2]
    if dados[fim:fim + 1] == b"<" and dados[volta - 1:volta] == b">":
        return []
    if dados[fim - 1:fim] == b"<" and dados[volta:volta + 1] == b">":
        causa = (
            "o /ByteRange inclui os sinais < e > que cercam a assinatura. "
            "A norma manda deixar os dois de fora"
        )
    else:
        causa = "o espaço deixado pelo /ByteRange não coincide com o lugar da assinatura em /Contents"
    return [Problema(
        "a assinatura cobre os bytes errados", causa,
        f"ISO 32000-1, 12.8.1, /ByteRange {intervalo}",
    )]


def _por_que_difere(assinatura, intervalo: list[int], dados: bytes) -> str:
    algoritmo = assinatura.md_algorithm
    try:
        guardado = next(
            a["values"][0].native for a in assinatura.signer_info["signed_attrs"]
            if a["type"].native == "message_digest"
        )
        cobertos = b"".join(
            dados[inicio:inicio + tamanho]
            for inicio, tamanho in zip(intervalo[::2], intervalo[1::2])
        )
        certo = hashlib.new(algoritmo, cobertos).digest()
        if guardado == hashlib.new(algoritmo, certo).digest():
            return (
                f"o hash foi calculado duas vezes: a assinatura guarda o {algoritmo.upper()} do hash, "
                "não o do arquivo. Costuma acontecer ao entregar um hash pronto a uma função "
                "que calcula o hash de novo"
            )
    except (StopIteration, ValueError):
        pass
    return "o arquivo mudou depois de assinado, ou o hash foi calculado sobre outros bytes"


def _cobertura(estado, ultima: bool) -> list[Problema]:
    if estado.coverage == SignatureCoverageLevel.ENTIRE_FILE:
        return []
    nivel = estado.modification_level
    regra = f"pyHanko: {estado.coverage.name}, {nivel.name if nivel is not None else 'sem análise'}"
    if estado.coverage < SignatureCoverageLevel.ENTIRE_REVISION:
        return [Problema("a assinatura não cobre a versão inteira do arquivo que ela assinou", "", regra)]
    if not estado.docmdp_ok or nivel is None or nivel == ModificationLevel.OTHER:
        return [Problema(
            "o arquivo foi alterado depois de assinado",
            "há conteúdo acrescentado no fim que a assinatura não cobre e que não é outra assinatura",
            regra,
        )]
    # depois da última assinatura só se aceita dado de validação de longo prazo
    if ultima and nivel != ModificationLevel.LTA_UPDATES:
        causa = (
            "há bytes sobrando no fim, sem assinatura" if nivel == ModificationLevel.NONE
            else "o formulário mudou depois dela"
        )
        return [Problema("a última assinatura não cobre o arquivo inteiro", causa, regra)]
    return []


def _cadeia(assinatura, estado) -> Problema:
    certificado = assinatura.signer_cert
    motivo = estado.trust_problem_indic
    if certificado.issuer == certificado.subject:
        causa = "o certificado é autoassinado: ninguém além do próprio assinante responde por ele"
    else:
        causa = (
            f'não foi possível ligar o certificado, emitido por "{certificado.issuer.human_friendly}", '
            "a uma das raízes informadas. Pode faltar um intermediário, ou o certificado pode "
            "estar vencido, revogado ou sem permissão para assinar"
        )
    return Problema(
        "o certificado do assinante não é confiável", causa,
        f"pyHanko: {motivo.standard_name if motivo else 'sem cadeia de confiança'}",
    )
