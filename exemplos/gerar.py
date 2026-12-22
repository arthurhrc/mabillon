"""Gera os PDFs de exemplo, bons e ruins, em exemplos/pdf.

Os PDFs são escritos aqui, byte a byte, para que cada defeito seja exatamente
o que o nome do arquivo diz. As chaves são criadas na hora e nunca vão a disco.
"""

import asyncio
import datetime
import hashlib
import sys
import warnings
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from PIL import ImageCms
from reportlab.pdfbase.ttfonts import TTFont

with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    from asn1crypto import keys
    from asn1crypto import x509 as asn1
    from pyhanko.sign.signers import SimpleSigner
    from pyhanko_certvalidator.registry import SimpleCertificateStore

FONTE = TTFont("Vera", "Vera.ttf").face
COR = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
ESPACO = 16384  # dígitos reservados para a assinatura

TEXTO = ["Contrato de prestação de serviços", "As partes combinam o valor de R$ 1.000,00.",
         "O pagamento vence no dia 10 de cada mês."]


def fluxo(dados: bytes, chaves: str = "") -> bytes:
    return f"<< {chaves} /Length {len(dados)} >>\nstream\n".encode() + dados + b"\nendstream"


def xmp(declara: str) -> bytes:
    return f"""<?xpacket begin="﻿" id="W5M0MpCehiHzreSzNTczkc9d"?>
<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
<rdf:Description rdf:about="" xmlns:dc="http://purl.org/dc/elements/1.1/">
<dc:title><rdf:Alt><rdf:li xml:lang="x-default">{TEXTO[0]}</rdf:li></rdf:Alt></dc:title>
</rdf:Description>
{declara}
</rdf:RDF></x:xmpmeta>
<?xpacket end="w"?>""".encode()


PDFA_2B = ('<rdf:Description rdf:about="" xmlns:pdfaid="http://www.aiim.org/pdfa/ns/id/">'
           "<pdfaid:part>2</pdfaid:part><pdfaid:conformance>B</pdfaid:conformance></rdf:Description>")
PDFUA_1 = ('<rdf:Description rdf:about="" xmlns:pdfuaid="http://www.aiim.org/pdfua/ns/id/">'
           "<pdfuaid:part>1</pdfuaid:part></rdf:Description>")


def montar(declara: str = PDFA_2B, *, embutir=True, cor=True, texto=True, assinar=False) -> bytes:
    """Monta um PDF de uma página, com marcações de acessibilidade."""
    objetos: dict[int, bytes] = {}
    extra = " /OutputIntents [<< /Type /OutputIntent /S /GTS_PDFA1 " \
            "/OutputConditionIdentifier (sRGB) /DestOutputProfile 6 0 R >>]" if cor else ""
    if assinar:
        extra += " /AcroForm << /Fields [20 0 R] /SigFlags 3 >>"
    objetos[1] = (
        "<< /Type /Catalog /Pages 2 0 R /Metadata 5 0 R /Lang (pt-BR) /MarkInfo << /Marked true >> "
        f"/ViewerPreferences << /DisplayDocTitle true >> /StructTreeRoot 9 0 R{extra} >>"
    ).encode()
    objetos[2] = b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>"
    anotacao = " /Annots [20 0 R]" if assinar else ""
    objetos[3] = (
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /StructParents 0 "
        f"/Tabs /S /Resources << /Font << /F1 7 0 R >> >>{anotacao} >>"
    ).encode()

    conteudo = b""
    for n, linha in enumerate(TEXTO if texto else []):
        letras = linha.encode("cp1252").replace(b"(", b"\\(").replace(b")", b"\\)")
        conteudo += (b"/%s << /MCID %d >> BDC\nBT /F1 %d Tf 60 %d Td (%s) Tj ET\nEMC\n"
                     % (b"P" if n else b"H1", n, 11 if n else 18, 760 - 30 * n, letras))
    objetos[4] = fluxo(conteudo or b"/Artifact BMC\n60 600 300 100 re f\nEMC\n")
    objetos[5] = fluxo(xmp(declara), "/Type /Metadata /Subtype /XML")
    if cor:
        objetos[6] = fluxo(COR, "/N 3")

    if embutir:
        larguras = " ".join(
            str(round(FONTE.charWidths.get(ord(bytes([c]).decode("cp1252", "replace")), FONTE.defaultWidth)))
            for c in range(32, 256)
        )
        objetos[7] = (
            "<< /Type /Font /Subtype /TrueType /BaseFont /BitstreamVeraSans /Encoding /WinAnsiEncoding "
            f"/FirstChar 32 /LastChar 255 /Widths [{larguras}] /FontDescriptor 8 0 R >>"
        ).encode()
        caixa = " ".join(str(round(v)) for v in FONTE.bbox)
        objetos[8] = (
            "<< /Type /FontDescriptor /FontName /BitstreamVeraSans /Flags 32 "
            f"/FontBBox [{caixa}] /ItalicAngle 0 /Ascent {round(FONTE.ascent)} "
            f"/Descent {round(FONTE.descent)} /CapHeight {round(FONTE.capHeight)} /StemV 80 /FontFile2 14 0 R >>"
        ).encode()
        objetos[14] = fluxo(FONTE._ttf_data, f"/Length1 {len(FONTE._ttf_data)}")
    else:
        objetos[7] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"

    blocos = [11 + n for n in range(len(TEXTO) if texto else 0)]
    refs = " ".join(f"{b} 0 R" for b in blocos)
    objetos[9] = f"<< /Type /StructTreeRoot /K 10 0 R /ParentTree << /Nums [0 [{refs}]] >> >>".encode()
    objetos[10] = f"<< /Type /StructElem /S /Document /P 9 0 R /K [{refs}] >>".encode()
    for n, bloco in enumerate(blocos):
        objetos[bloco] = (
            f"<< /Type /StructElem /S /{'P' if n else 'H1'} /P 10 0 R /Pg 3 0 R /K {n} >>"
        ).encode()

    if assinar:
        objetos[20] = (b"<< /Type /Annot /Subtype /Widget /F 132 /FT /Sig /Rect [0 0 0 0] "
                       b"/T (Assinatura1) /P 3 0 R /V 21 0 R >>")
        objetos[21] = (
            b"<< /Type /Sig /Filter /Adobe.PPKLite /SubFilter /adbe.pkcs7.detached "
            b"/ByteRange [0000000000 0000000000 0000000000 0000000000] /Contents <"
            + b"0" * ESPACO + b"> >>"
        )
    return escrever(b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n", objetos)


def escrever(inicio: bytes, objetos: dict[int, bytes], anterior: int | None = None) -> bytes:
    """Escreve os objetos e a tabela xref depois de `inicio`."""
    saida = bytearray(inicio)
    xref = "" if anterior is not None else "0 1\n0000000000 65535 f \n"
    for numero, corpo in sorted(objetos.items()):
        xref += f"{numero} 1\n{len(saida):010d} 00000 n \n"
        saida += b"%d 0 obj\n" % numero + corpo + b"\nendobj\n"
    onde = len(saida)
    identificador = hashlib.md5(bytes(saida[:2000]), usedforsecurity=False).hexdigest()
    antes = f" /Prev {anterior}" if anterior is not None else ""
    saida += (f"xref\n{xref}trailer\n<< /Size 22 /Root 1 0 R /ID [<{identificador}> <{identificador}>]"
              f"{antes} >>\nstartxref\n{onde}\n%%EOF\n").encode()
    return bytes(saida)


def assinar(pdf: bytes, assinante: SimpleSigner, *, hash_duplo=False, delimitadores=False) -> bytes:
    """Assina o PDF. Os dois defeitos são os que a biblioteca Kardec tinha."""
    abre = pdf.index(b"/Contents <0") + len(b"/Contents ")
    fecha = pdf.index(b">", abre)
    # certo: o < e o > ficam fora dos bytes assinados
    fim, volta = (abre + 1, fecha) if delimitadores else (abre, fecha + 1)
    intervalo = b"[%010d %010d %010d %010d]" % (0, fim, volta, len(pdf) - volta)
    pdf = pdf.replace(b"[0000000000 0000000000 0000000000 0000000000]", intervalo)
    resumo = hashlib.sha256(pdf[:fim] + pdf[volta:]).digest()
    if hash_duplo:
        resumo = hashlib.sha256(resumo).digest()
    cms = asyncio.run(assinante.async_sign(resumo, "sha256")).dump().hex().encode()
    return pdf[:abre + 1] + cms.ljust(ESPACO, b"0") + pdf[fecha:]


def alterar(pdf: bytes) -> bytes:
    """Troca o conteúdo da página com uma atualização no fim, como faz um editor de PDF."""
    anterior = int(pdf.rpartition(b"startxref\n")[2].split()[0])
    novo = b"/P << /MCID 0 >> BDC\nBT /F1 18 Tf 60 760 Td (Valor: R$ 9.000,00) Tj ET\nEMC\n"
    return escrever(pdf, {4: fluxo(novo)}, anterior)


def certificado(nome: str, emissor=None):
    """Cria chave e certificado. Sem emissor, é uma raiz autoassinada."""
    chave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    sujeito = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, nome)])
    chave_ca, cert_ca = emissor or (chave, None)
    agora = datetime.datetime.now(datetime.timezone.utc)
    raiz = emissor is None
    cert = (
        x509.CertificateBuilder()
        .subject_name(sujeito)
        .issuer_name(cert_ca.subject if cert_ca else sujeito)
        .public_key(chave.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(agora - datetime.timedelta(days=1))
        .not_valid_after(agora + datetime.timedelta(days=30))
        .add_extension(x509.BasicConstraints(ca=raiz, path_length=None), critical=True)
        .add_extension(x509.KeyUsage(
            digital_signature=not raiz, content_commitment=not raiz, key_cert_sign=raiz, crl_sign=raiz,
            key_encipherment=False, data_encipherment=False, key_agreement=False,
            encipher_only=False, decipher_only=False,
        ), critical=True)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(chave.public_key()), critical=False)
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(chave_ca.public_key()), critical=False)
        .sign(chave_ca, hashes.SHA256())
    )
    return chave, cert


def criar_assinante(chave, cert) -> SimpleSigner:
    der = chave.private_bytes(
        serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    return SimpleSigner(
        signing_cert=asn1.Certificate.load(cert.public_bytes(serialization.Encoding.DER)),
        signing_key=keys.PrivateKeyInfo.load(der),
        cert_registry=SimpleCertificateStore(),
    )


def gerar(pasta: Path) -> None:
    pasta.mkdir(parents=True, exist_ok=True)
    raiz = certificado("Raiz de teste do Mabillon")
    assinante = criar_assinante(*certificado("Assinante de teste", raiz))
    base = montar(assinar=True)
    valido = assinar(base, assinante)
    arquivos = {
        "valido.pdf": valido,
        "acessivel.pdf": montar(PDFUA_1),
        "hash-duplo.pdf": assinar(base, assinante, hash_duplo=True),
        "delimitadores.pdf": assinar(base, assinante, delimitadores=True),
        "alterado.pdf": alterar(valido),
        "falso-pdfa.pdf": montar(embutir=False, cor=False),
        "sem-texto.pdf": montar(texto=False),
        "raiz.pem": raiz[1].public_bytes(serialization.Encoding.PEM),
    }
    for nome, dados in arquivos.items():
        (pasta / nome).write_bytes(dados)


if __name__ == "__main__":
    destino = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "pdf"
    gerar(destino)
    print(f"exemplos gravados em {destino}")
