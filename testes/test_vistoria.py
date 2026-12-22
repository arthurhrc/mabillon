import io
import json
import os
import shutil
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from pypdf import PdfReader, PdfWriter
from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
from pyhanko.sign.signers import PdfSignatureMetadata, sign_pdf

RAIZ = Path(__file__).parent.parent
sys.path.insert(0, str(RAIZ / "exemplos"))

import gerar  # noqa: E402
from vistoria import comentario, relato, verapdf  # noqa: E402
from vistoria.__main__ import vistoriar  # noqa: E402
from vistoria.promessas import ErroDeUso, Problema, Resultado, achar, ler  # noqa: E402

com_java = pytest.mark.skipif(
    not shutil.which("java") and not os.environ.get("CI"), reason="precisa de Java"
)


@pytest.fixture(scope="session")
def pdfs(tmp_path_factory):
    pasta = tmp_path_factory.mktemp("exemplos com acentuação")
    gerar.gerar(pasta)
    return pasta


@pytest.fixture(scope="session")
def assinante():
    return gerar.criar_assinante(*gerar.certificado("Autoassinado"))


def problemas(caminho, promessa, raizes=()):
    (resultado,) = vistoriar(f"{caminho}: {promessa}", [str(r) for r in raizes])
    return resultado.promessas[promessa]


def test_valido_passa(pdfs):
    assert problemas(pdfs / "valido.pdf", "assinatura") == []
    assert problemas(pdfs / "valido.pdf", "assinatura-confiavel", [pdfs / "raiz.pem"]) == []


def test_hash_duplo(pdfs):
    (p,) = problemas(pdfs / "hash-duplo.pdf", "assinatura")
    assert "calculado duas vezes" in p.causa


def test_delimitadores(pdfs):
    (p,) = problemas(pdfs / "delimitadores.pdf", "assinatura")
    assert "inclui os sinais < e >" in p.causa


def test_os_dois_defeitos_juntos_como_no_kardec(tmp_path, assinante):
    pdf = gerar.assinar(gerar.montar(assinar=True), assinante, hash_duplo=True, delimitadores=True)
    (tmp_path / "a.pdf").write_bytes(pdf)
    causas = " ".join(p.causa for p in problemas(tmp_path / "a.pdf", "assinatura"))
    assert "calculado duas vezes" in causas and "inclui os sinais < e >" in causas


def test_alterado_depois_de_assinado(pdfs, tmp_path):
    (p,) = problemas(pdfs / "alterado.pdf", "assinatura")
    assert "alterado depois" in p.resumo
    dados = (pdfs / "valido.pdf").read_bytes()
    (tmp_path / "a.pdf").write_bytes(dados.replace(b"1.000,00", b"9.000,00"))
    (p,) = problemas(tmp_path / "a.pdf", "assinatura")
    assert "mudou depois de assinado" in p.causa
    # lixo no fim, sem atualização de verdade
    (tmp_path / "b.pdf").write_bytes(dados + b"% sobra\n")
    (p,) = problemas(tmp_path / "b.pdf", "assinatura")
    assert "bytes sobrando" in p.causa


def test_sem_assinatura(pdfs):
    (p,) = problemas(pdfs / "acessivel.pdf", "assinatura")
    assert "não tem assinatura" in p.resumo


def test_duas_assinaturas(pdfs, tmp_path, assinante):
    saida = sign_pdf(
        IncrementalPdfFileWriter(io.BytesIO((pdfs / "valido.pdf").read_bytes())),
        PdfSignatureMetadata(field_name="Assinatura2"), assinante, output=io.BytesIO(),
    ).getvalue()
    (tmp_path / "duas.pdf").write_bytes(saida)
    assert problemas(tmp_path / "duas.pdf", "assinatura") == []
    # só a segunda é autoassinada
    (p,) = problemas(tmp_path / "duas.pdf", "assinatura-confiavel", [pdfs / "raiz.pem"])
    assert "Assinatura2" in p.resumo and "autoassinado" in p.causa


def test_raiz_errada(pdfs, tmp_path):
    from cryptography.hazmat.primitives.serialization import Encoding
    outra = tmp_path / "outra.pem"
    outra.write_bytes(gerar.certificado("Outra raiz")[1].public_bytes(Encoding.PEM))
    (p,) = problemas(pdfs / "valido.pdf", "assinatura-confiavel", [outra])
    assert "Raiz de teste da Vistoria" in p.causa


def test_cadeia_boa_nao_salva_assinatura_quebrada(pdfs):
    assert problemas(pdfs / "hash-duplo.pdf", "assinatura-confiavel", [pdfs / "raiz.pem"])


def test_confiavel_exige_raiz(pdfs):
    with pytest.raises(ErroDeUso, match="raizes"):
        vistoriar(f"{pdfs}/valido.pdf: assinatura-confiavel")


def test_estrutura(pdfs, tmp_path):
    assert problemas(pdfs / "valido.pdf", "texto") == []
    assert problemas(pdfs / "valido.pdf", "fontes") == []
    assert "não há texto" in problemas(pdfs / "sem-texto.pdf", "texto")[0].resumo
    assert "Helvetica" in problemas(pdfs / "falso-pdfa.pdf", "fontes")[0].resumo

    (tmp_path / "lixo.pdf").write_bytes(b"isto nao e um pdf")
    assert "não abre" in problemas(tmp_path / "lixo.pdf", "abre")[0].resumo
    # o que não deu para conferir não conta como cumprido
    assert problemas(tmp_path / "lixo.pdf", "texto")
    assert problemas(tmp_path / "lixo.pdf", "assinatura")
    vazio = PdfWriter()
    vazio.write(tmp_path / "vazio.pdf")
    assert "nenhuma página" in problemas(tmp_path / "vazio.pdf", "abre")[0].resumo
    cifrado = PdfWriter(clone_from=PdfReader(pdfs / "valido.pdf"))
    cifrado.encrypt("segredo", algorithm="AES-256")
    cifrado.write(tmp_path / "cifrado.pdf")
    assert "senha" in problemas(tmp_path / "cifrado.pdf", "abre")[0].resumo


@com_java
def test_verapdf(pdfs):
    resultados = {Path(r.arquivo).name: r.promessas for r in vistoriar(
        f"{pdfs}/valido.pdf: pdfa-2b, pdfa-1b\n"
        f"{pdfs}/falso-pdfa.pdf: pdfa-2b\n"
        f"{pdfs}/acessivel.pdf: pdfua-1, pdfa-2b"
    )}
    assert resultados["valido.pdf"]["pdfa-2b"] == []
    assert resultados["acessivel.pdf"]["pdfua-1"] == []
    # conforme com uma norma não vale para outra
    for nome, promessa in (("valido.pdf", "pdfa-1b"), ("acessivel.pdf", "pdfa-2b")):
        assert any("não declara" in p.resumo for p in resultados[nome][promessa])
    resumos = [p.resumo for p in resultados["falso-pdfa.pdf"]["pdfa-2b"]]
    assert any("fonte" in r for r in resumos) and any("cores" in r for r in resumos)


@com_java
def test_verapdf_sem_veredito_reprova(pdfs, tmp_path):
    (tmp_path / "lixo.pdf").write_bytes(b"%PDF-1.7\nlixo")
    achado = verapdf.verificar({"pdfa-2b": [str(tmp_path / "lixo.pdf"), str(pdfs / "valido.pdf")]})
    assert achado[str(tmp_path / "lixo.pdf")]["pdfa-2b"]
    assert achado[str(pdfs / "valido.pdf")]["pdfa-2b"] == []


def test_checksum_errado_nao_roda(tmp_path, monkeypatch):
    monkeypatch.setenv("VISTORIA_CACHE", str(tmp_path / "cache"))
    monkeypatch.setattr(verapdf.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(b"trocado"))
    with pytest.raises(ErroDeUso, match="checksum"):
        verapdf._instalar("java")
    assert not (tmp_path / "cache").exists()


def test_ler_e_achar(pdfs):
    assert ler("# nota\n\nC:\\saida\\*.pdf: assinatura, PDFA-2B") == [
        ("C:\\saida\\*.pdf", ["assinatura", "pdfa-2b"])
    ]
    for ruim in ("", "a.pdf", "a.pdf:", ": texto", "a.pdf: pdfa"):
        with pytest.raises(ErroDeUso):
            ler(ruim)
    arquivos, vazios = achar(ler(f"{pdfs}/v*.pdf: texto\n{pdfs}/*.pdf: fontes\nnada/*.pdf: texto"))
    assert arquivos[(pdfs / "valido.pdf").as_posix()] == ["abre", "texto", "fontes"]
    assert vazios == ["nada/*.pdf"]


def test_padrao_vazio_reprova():
    (resultado,) = vistoriar("nada/*.pdf: texto")
    assert not resultado.passou


def test_nome_de_arquivo_nao_vira_marcacao():
    ruim = Resultado("a|<img src=x>@alguem,b:%0A.pdf", {"abre": [Problema("x\n::warning::y")]})
    texto = relato.markdown([ruim])
    assert "<img" not in texto and "@alguem" not in texto and "a|" not in texto
    anotacao = relato.anotacoes([ruim])
    assert "\n" not in anotacao and "@alguem%2Cb%3A%250A.pdf" in anotacao


def test_codigos_de_saida(pdfs):
    def rodar(*argumentos):
        ambiente = {k: v for k, v in os.environ.items() if k != "VISTORIA_ACTION"}
        return subprocess.run(
            [sys.executable, "-m", "vistoria", *argumentos], cwd=RAIZ, env=ambiente, capture_output=True
        ).returncode

    assert rodar(f"{pdfs}/valido.pdf: assinatura") == 0
    assert rodar(f"{pdfs}/hash-duplo.pdf: assinatura") == 1
    assert rodar(f"{pdfs}/valido.pdf: inventada") == 2


def test_comentario_unico(tmp_path, monkeypatch):
    comentarios = [{"id": 1, "user": {"type": "User"}, "body": "<!-- vistoria ci / pdf -->"}]

    class Api(BaseHTTPRequestHandler):
        def responder(self):
            corpo = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            if self.command == "POST":
                comentarios.append({"id": 2, "user": {"type": "Bot"}, **json.loads(corpo)})
            elif self.command == "PATCH":
                assert self.path.endswith("/comments/2")
                comentarios[1] |= json.loads(corpo)
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(comentarios).encode())

        do_GET = do_POST = do_PATCH = responder

        def log_message(self, *_):
            pass

    servidor = HTTPServer(("127.0.0.1", 0), Api)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    evento = tmp_path / "evento.json"
    evento.write_text('{"pull_request": {"number": 7}}')
    for nome, valor in {
        "GITHUB_EVENT_PATH": str(evento), "GITHUB_WORKFLOW": "ci", "GITHUB_JOB": "pdf",
        "GITHUB_REPOSITORY": "a/b", "GITHUB_TOKEN": "x",
        "GITHUB_API_URL": f"http://127.0.0.1:{servidor.server_port}",
    }.items():
        monkeypatch.setenv(nome, valor)
    try:
        assert comentario.publicar("primeiro") is None
        assert comentario.publicar("segundo") is None
    finally:
        servidor.shutdown()
        servidor.server_close()
    assert len(comentarios) == 2 and comentarios[1]["body"].endswith("segundo")
    # sem a API o veredito continua valendo, com um aviso
    assert "pull-requests: write" in comentario.publicar("terceiro")
