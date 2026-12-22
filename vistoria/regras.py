"""Traduz as regras mais comuns do veraPDF para linguagem simples.

Regra sem tradução aparece com a descrição original, em inglês.
"""

from .promessas import Problema

FONTE = (
    "uma fonte usada no texto não está dentro do arquivo",
    "sem a fonte, o documento pode aparecer diferente em outro computador ou daqui a alguns anos",
)
LETRAS = (
    "falta na fonte embutida alguma letra que o texto usa",
    "o recorte da fonte deixou letras de fora, e elas podem aparecer em branco",
)
CORES = (
    "as cores dependem do aparelho que mostra o arquivo",
    "falta o perfil de cor (OutputIntent com ICC) que diz como cada cor deve aparecer",
)
METADADOS = (
    "faltam os metadados XMP do documento",
    "é neles que o arquivo se identifica e declara a norma que segue",
)
DECLARA = (
    "o arquivo não declara este nível de PDF/A",
    "o campo pdfaid dos metadados XMP está ausente ou diz outra versão ou outro nível",
)
SENHA = ("o arquivo está cifrado", "PDF/A proíbe senha e restrição, para o arquivo continuar legível")
IDENTIFICADOR = ("falta o identificador do arquivo", "o trailer precisa da chave /ID")
SOBRA = ("há dados depois do fim do arquivo", "algo foi escrito depois do último %%EOF")
ACAO = ("o arquivo tem JavaScript ou outra ação proibida", "PDF/A não aceita conteúdo que executa algo")
FLUXO = (
    "um bloco de dados do arquivo está mal delimitado",
    "as palavras stream e endstream precisam de quebra de linha no lugar certo",
)
DIVERGE = (
    "os metadados do arquivo se contradizem",
    "título, autor ou datas diferem entre o dicionário Info e o XMP",
)
IDIOMA = (
    "o idioma de algum texto não está definido",
    "sem idioma (/Lang), o leitor de tela pode pronunciar tudo errado",
)

# cláusula -> {teste: explicação}, ou só a explicação quando vale para todos os testes
PDFA_1 = {
    "6.1.3": {1: IDENTIFICADOR, 2: SENHA, 3: SOBRA},
    "6.2.3.3": CORES, "6.3.4": FONTE, "6.3.5": {1: LETRAS}, "6.6.1": {1: ACAO},
    "6.7.2": {1: METADADOS}, "6.7.3": DIVERGE, "6.7.11": DECLARA,
}
PDFA_2_E_3 = {
    "6.1.3": {1: IDENTIFICADOR, 2: SENHA, 3: SOBRA}, "6.1.7.1": {2: FLUXO},
    "6.2.4.3": CORES, "6.2.11.4.1": {1: FONTE, 2: LETRAS}, "6.5.1": {1: ACAO},
    "6.6.2.1": {1: METADADOS}, "6.6.4": DECLARA,
}
PDFA_4 = {
    "6.1.3": {1: IDENTIFICADOR, 2: SENHA, 3: SOBRA},
    "6.2.4.3": CORES, "6.2.10.4.1": {1: FONTE, 2: LETRAS}, "6.6.1": {1: ACAO},
    "6.7.2.1": {1: METADADOS}, "6.7.3": DECLARA,
}
PDFUA_1 = {
    "5": (
        "o arquivo não declara PDF/UA",
        "o campo pdfuaid dos metadados XMP está ausente ou diz outra versão",
    ),
    "7.1": {
        3: (
            "há conteúdo que o leitor de tela não sabe se deve ler",
            "todo conteúdo precisa de uma marcação (tag) ou ser marcado como decorativo",
        ),
        8: METADADOS,
        9: ("o documento não tem título", "falta dc:title nos metadados XMP, que o leitor de tela anuncia"),
        10: (
            "o leitor mostra o nome do arquivo no lugar do título",
            "falta DisplayDocTitle nas preferências de visualização",
        ),
        11: (
            "o documento não tem estrutura de títulos e parágrafos",
            "sem as marcações (tags), o leitor de tela não sabe a ordem nem o papel de cada trecho",
        ),
    },
    "7.2": {n: IDIOMA for n in (2, 21, 22, 23, 24, 25, 30, 31, 32, 33, 34)},
    "7.3": {1: ("há imagem sem descrição", "quem usa leitor de tela não sabe o que a figura mostra")},
    "7.21.4.1": {1: FONTE, 2: LETRAS},
}


def _tabela(promessa: str) -> dict:
    if promessa.startswith("pdfa-1"):
        return PDFA_1
    if promessa.startswith("pdfa-4"):
        return PDFA_4
    if promessa.startswith("pdfa-"):
        return PDFA_2_E_3
    return PDFUA_1 if promessa == "pdfua-1" else {}


def explicar(promessa: str, regra: dict) -> Problema:
    clausula, teste = regra["clause"], int(regra["testNumber"])
    achado = _tabela(promessa).get(clausula)
    if isinstance(achado, dict):
        achado = achado.get(teste)
    resumo, causa = achado or ("uma regra da norma não foi cumprida", regra["description"])
    vezes = int(regra.get("failedChecks") or 1)
    codigo = f'{regra["specification"]}, {clausula}, teste {teste}'
    return Problema(resumo, causa, codigo + (f", {vezes} vezes" if vezes > 1 else ""))
