# Mabillon

*A GitHub Action that checks whether your PDFs keep their promises: valid digital signature, PDF/A, PDF/UA, extractable text, embedded fonts. It uses pyHanko and veraPDF, not the software that made the file, and explains each failure in plain Portuguese. [Read this in English](README.en.md).*

Confere, a cada PR, se os seus PDFs cumprem o que prometem.

Você diz quais arquivos e o que cada um promete: assinatura válida, PDF/A, PDF/UA, texto, fontes embutidas. O Mabillon confere com ferramentas que não são as que geraram o arquivo. Quando a promessa não se sustenta, ele reprova e explica a causa.

```
$ mabillon "exemplos/pdf/hash-duplo.pdf: assinatura" "exemplos/pdf/delimitadores.pdf: assinatura"
2 arquivo(s), 2 reprovado(s)

reprovado  exemplos/pdf/hash-duplo.pdf
  assinatura: a assinatura não corresponde ao conteúdo do arquivo
    causa: o hash foi calculado duas vezes: a assinatura guarda o SHA256 do hash, não o do arquivo. Costuma acontecer ao entregar um hash pronto a uma função que calcula o hash de novo
    regra: pyHanko: intact=False
  cumpre: abre

reprovado  exemplos/pdf/delimitadores.pdf
  assinatura: a assinatura cobre os bytes errados
    causa: o /ByteRange inclui os sinais < e > que cercam a assinatura. A norma manda deixar os dois de fora
    regra: ISO 32000-1, 12.8.1, /ByteRange [0, 70159, 86543, 565]
  cumpre: abre
```

Os dois defeitos são reais. A [Kardec](https://github.com/arthurhrc/kardec), minha biblioteca de PDF em Go, assinava com os dois ao mesmo tempo na versão 1.0.0, e os testes dela passavam. Só apareceu quando outra ferramenta abriu o arquivo.

## Por que Mabillon

Jean Mabillon (1632-1707) foi um monge beneditino francês. Em 1675, o jesuíta Daniel van Papenbroeck pôs em dúvida documentos antigos guardados na abadia de Saint-Denis. Mabillon respondeu em 1681 com *De re diplomatica*, que mostrava como separar um documento autêntico de um falso examinando o próprio documento: as características físicas, a escrita, o estilo, os selos e as assinaturas. O livro é considerado a base da diplomática, o estudo da autenticidade de documentos.

A ferramenta faz o equivalente com PDFs: não aceita a palavra de quem gerou o arquivo, examina o que está dentro dele. O nome é uma homenagem a esse método.

## No GitHub

```yaml
on: pull_request
permissions:
  contents: read
  pull-requests: write # só para o comentário
jobs:
  pdf:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - run: make contratos # o que gera os seus PDFs
      - uses: arthurhrc/mabillon@v1
        with:
          comentar: true
          promessas: |
            dist/contratos/*.pdf: assinatura, pdfa-2b
            dist/**/*.pdf: texto, fontes
```

`v1` acompanha a versão 1 mais recente. Se ela ainda não aparecer nas [tags](https://github.com/arthurhrc/mabillon/tags), a versão 1.0.0 não saiu: use `@main`.

O resultado aparece no resumo da execução, em anotações e, com `comentar: true`, em um comentário do PR que é atualizado a cada execução. Em PR vindo de fork o GitHub não deixa comentar; o veredito continua valendo.

| Entrada | Para que serve | Padrão |
|---|---|---|
| `promessas` | uma linha por padrão: `padrão: promessa, promessa` | obrigatória |
| `raizes` | certificados raiz para `assinatura-confiavel`, um caminho por linha | vazio |
| `comentar` | `true` mantém um comentário no PR | `false` |
| `token` | token usado para comentar | o do próprio job |

| Saída | O que traz |
|---|---|
| `resumo` | caminho do resultado em Markdown, também quando reprova |

O passo falha quando alguma promessa não se sustenta. PDF/A e PDF/UA precisam de Java, que já vem nas máquinas do GitHub.

## Promessas

| Promessa | O que é conferido | Com |
|---|---|---|
| `abre` | abre sem senha e tem páginas; vale sempre | pypdf |
| `texto` | há texto para copiar e buscar | pypdf |
| `fontes` | as fontes das páginas estão dentro do arquivo | pypdf |
| `assinatura` | íntegra, feita com a chave do certificado, e a última cobre o arquivo inteiro | pyHanko |
| `assinatura-confiavel` | tudo de `assinatura`, e o certificado chega a uma das `raizes` | pyHanko |
| `pdfa-1a` `1b` `2a` `2b` `2u` `3a` `3b` `3u` `4` `4e` `4f` | conformidade PDF/A | veraPDF |
| `pdfua-1` `pdfua-2` | as regras de PDF/UA que uma máquina consegue conferir | veraPDF |

Um arquivo que casa com vários padrões soma as promessas. Um padrão que não acha nenhum arquivo reprova, porque costuma ser um PDF que deixou de ser gerado.

## No seu computador

Precisa de Python 3.11 ou mais novo, e de Java 8 ou mais novo para PDF/A e PDF/UA.

```sh
git clone https://github.com/arthurhrc/mabillon
cd mabillon
pip install -e ".[dev]"
python exemplos/gerar.py
mabillon "exemplos/pdf/*.pdf: assinatura"
```

O código de saída é 0 se tudo passou, 1 se algo reprovou e 2 se a verificação não pôde ser feita.

Os exemplos são gerados na hora, com chaves que nunca vão a disco:

| Exemplo | O que acontece |
|---|---|
| `valido` | assinado e PDF/A-2b, cumpre os dois |
| `acessivel` | PDF/UA-1 |
| `hash-duplo` | assinatura com o hash calculado duas vezes |
| `delimitadores` | `/ByteRange` que inclui `<` e `>` |
| `alterado` | valor do contrato trocado depois de assinar |
| `falso-pdfa` | os metadados dizem PDF/A-2b, mas falta a fonte e o perfil de cor |
| `sem-texto` | só desenho |

## Limites

- Passar não prova que o documento está certo. Prova que ele cumpre estas promessas, segundo estas ferramentas.
- `assinatura` não diz quem assinou. Um certificado autoassinado passa. Para conferir a origem, use `assinatura-confiavel`.
- A revogação do certificado não é consultada na internet; só contam as listas que já vierem no arquivo. Carimbos do tempo não são validados.
- Para ICP-Brasil, informe a raiz em `raizes`. As regras próprias das políticas de assinatura ICP-Brasil não são conferidas, e não testei com um certificado real.
- PDF/UA tem exigências que só uma pessoa avalia, como se a descrição de uma imagem faz sentido.
- `texto` passa se uma única página tiver texto, e não confere se as letras saem certas. `fontes` olha as páginas e os formulários dentro delas, não as anotações.
- As regras mais comuns do veraPDF estão traduzidas. As outras aparecem com a descrição original, em inglês.
- PDF com senha de abertura reprova.

## Ferramentas

As versões são fixas. As bibliotecas Python da action são instaladas com hash, e o veraPDF é baixado do site oficial na primeira vez e só roda se o SHA-256 conferir.

- [pyHanko](https://github.com/MatthiasValvekens/pyHanko) 0.38.2, licença MIT
- [pypdf](https://github.com/py-pdf/pypdf) 7.4.2, licença BSD
- [veraPDF](https://verapdf.org) 1.30.4, licença GPLv3+ ou MPLv2+. Roda como programa separado e não é distribuído aqui

MIT
