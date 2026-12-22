"""Confere PDF/A e PDF/UA com o veraPDF, baixado em versão fixa e com checksum."""

import hashlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

from .promessas import PERFIS, ErroDeUso, Problema
from .regras import explicar

VERSAO = "1.30.4"
URL = f"https://software.verapdf.org/rel/1.30/verapdf-greenfield-{VERSAO}-installer.zip"
SHA256_ZIP = "04415ef3f149526a3048b9889723e81320ddf013bd891bcc7f0f297f3eadcc23"
SHA256_JAR = "61f833f6766ca277784fe70b2048161b2ca65ee0de2f3ba092b822ba883c63ac"
INSTALACAO = """<?xml version="1.0" encoding="UTF-8" standalone="no"?>
<AutomatedInstallation langpack="eng">
<com.izforge.izpack.panels.htmlhello.HTMLHelloPanel id="welcome"/>
<com.izforge.izpack.panels.target.TargetPanel id="install_dir"><installpath>verapdf</installpath></com.izforge.izpack.panels.target.TargetPanel>
<com.izforge.izpack.panels.packs.PacksPanel id="sdk_pack_select">
<pack index="0" name="veraPDF GUI" selected="false"/>
<pack index="1" name="veraPDF CLI" selected="true"/>
<pack index="2" name="veraPDF Documentation" selected="false"/>
<pack index="3" name="veraPDF Sample Plugins" selected="false"/>
</com.izforge.izpack.panels.packs.PacksPanel>
<com.izforge.izpack.panels.install.InstallPanel id="install"/>
<com.izforge.izpack.panels.finish.FinishPanel id="finish"/>
</AutomatedInstallation>
"""
POR_VEZ = 50


def verificar(pedidos: dict[str, list[str]]) -> dict[str, dict[str, list[Problema]]]:
    """Recebe {promessa: arquivos} e devolve {arquivo: {promessa: problemas}}."""
    java = _java()
    jar = _instalar(java)
    resultado: dict[str, dict[str, list[Problema]]] = {}
    for promessa, arquivos in pedidos.items():
        for inicio in range(0, len(arquivos), POR_VEZ):
            lote = arquivos[inicio:inicio + POR_VEZ]
            for arquivo, problemas in zip(lote, _rodar(java, jar, promessa, lote)):
                resultado.setdefault(arquivo, {})[promessa] = problemas
    return resultado


def _rodar(java: str, jar: Path, promessa: str, arquivos: list[str]) -> list[list[Problema]]:
    with tempfile.TemporaryDirectory(prefix="vistoria-") as pasta:
        # nomes simples evitam problemas de acento entre Java e o terminal
        copias = []
        for numero, arquivo in enumerate(arquivos):
            copia = Path(pasta) / f"{numero}.pdf"
            shutil.copyfile(arquivo, copia)
            copias.append(str(copia))
        saida = _executar(
            [java, "-jar", str(jar), "-f", PERFIS[promessa], "--format", "json",
             "--maxfailuresdisplayed", "1", *copias],
        )
    try:
        relatorio = json.loads(saida.stdout.decode("utf-8", "replace"))["report"]
        itens = {Path(j["itemDetails"]["name"]).name: j for j in relatorio["jobs"]}
    except (ValueError, KeyError, TypeError) as erro:
        raise ErroDeUso(f"o veraPDF não devolveu um relatório: {_fim(saida)}") from erro
    return [_ler(itens.get(f"{n}.pdf") or {}, promessa) for n in range(len(arquivos))]


def _ler(item: dict, promessa: str) -> list[Problema]:
    validacao = item.get("validationResult")
    if isinstance(validacao, list):
        validacao = validacao[0] if validacao else None
    if not validacao or "compliant" not in validacao:
        # sem veredito não há aprovação
        motivo = (item.get("taskException") or {}).get("exceptionMessage", "sem resultado")
        return [Problema("o veraPDF não conseguiu ler o arquivo", regra=f"veraPDF: {motivo}")]
    if validacao["compliant"] is True:
        return []
    problemas = [
        explicar(promessa, regra)
        for regra in validacao["details"]["ruleSummaries"] if regra["status"] == "failed"
    ]
    return problemas or [Problema("o veraPDF reprovou o arquivo sem dizer a regra")]


def _java() -> str:
    casa = os.environ.get("JAVA_HOME")
    java = (casa and shutil.which("java", path=str(Path(casa) / "bin"))) or shutil.which("java")
    if not java:
        raise ErroDeUso("PDF/A e PDF/UA precisam de Java 8 ou mais novo, e não achei o comando java")
    return java


def _instalar(java: str) -> Path:
    base = Path(os.environ.get("VISTORIA_CACHE") or Path.home() / ".cache" / "vistoria")
    jar = base / f"verapdf-{VERSAO}.jar"
    if jar.is_file() and _sha256(jar.read_bytes()) == SHA256_JAR:
        return jar
    try:
        with urllib.request.urlopen(URL, timeout=120) as resposta:
            pacote = resposta.read()
    except OSError as erro:
        raise ErroDeUso(f"não consegui baixar o veraPDF de {URL}: {erro}") from erro
    if _sha256(pacote) != SHA256_ZIP:
        raise ErroDeUso("o veraPDF baixado não tem o checksum esperado e não foi usado")
    base.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="instala-", dir=base) as pasta:
        pasta = Path(pasta)
        with zipfile.ZipFile(io.BytesIO(pacote)) as conteudo:
            nome = next(n for n in conteudo.namelist() if n.endswith(".jar"))
            (pasta / "instalador.jar").write_bytes(conteudo.read(nome))
        roteiro = INSTALACAO.replace(">verapdf<", f">{escape((pasta / 'verapdf').as_posix())}<")
        (pasta / "auto.xml").write_text(roteiro, encoding="utf-8")
        saida = _executar([java, "-jar", str(pasta / "instalador.jar"), str(pasta / "auto.xml")])
        novo = pasta / "verapdf" / "bin" / f"cli-{VERSAO}.jar"
        if not novo.is_file():
            raise ErroDeUso(f"a instalação do veraPDF falhou: {_fim(saida)}")
        if _sha256(novo.read_bytes()) != SHA256_JAR:
            raise ErroDeUso("o veraPDF instalado não tem o checksum esperado e não foi usado")
        novo.replace(jar)
    return jar


def _executar(comando: list[str]) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(comando, capture_output=True, timeout=600)
    except subprocess.TimeoutExpired as erro:
        raise ErroDeUso("o veraPDF passou de 10 minutos sem responder") from erro


def _fim(saida: subprocess.CompletedProcess) -> str:
    return saida.stderr.decode("utf-8", "replace").strip()[-400:]


def _sha256(dados: bytes) -> str:
    return hashlib.sha256(dados).hexdigest()
