# Mabillon

Checks, on every pull request, whether your PDFs keep their promises. [Versão em português](README.md).

You say which files to check and what each one promises: a valid signature, PDF/A, PDF/UA, text, embedded fonts. Mabillon checks them with tools other than the one that made the file. When a promise does not hold, the step fails and the report says why.

**The report is in Portuguese.** So are the names of the inputs and promises. Everything you need to use them is below.

## Usage

```yaml
on: pull_request
permissions:
  contents: read
  pull-requests: write # only for the comment
jobs:
  pdf:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - run: make contracts # whatever builds your PDFs
      - uses: arthurhrc/mabillon@v1
        with:
          comentar: true
          promessas: |
            dist/contracts/*.pdf: assinatura, pdfa-2b
            dist/**/*.pdf: texto, fontes
```

`v1` follows the latest version 1 release. If it is not in the [tags](https://github.com/arthurhrc/mabillon/tags) yet, 1.0.0 has not been released: use `@main`.

The result appears in the job summary, in annotations and, with `comentar: true`, in a single pull request comment that is updated on every run. GitHub does not allow comments on pull requests from forks; the check itself still works.

| Input | Meaning | Default |
|---|---|---|
| `promessas` | the promises, one `glob: promise, promise` per line | required |
| `raizes` | root certificates (PEM or DER) for `assinatura-confiavel`, one path per line | empty |
| `comentar` | `true` keeps a comment on the pull request | `false` |
| `token` | token used to comment | the job's token |

| Output | Meaning |
|---|---|
| `resumo` | path to the report in Markdown, also written when a promise fails |

## Promises

| Promise | What is checked | With |
|---|---|---|
| `abre` | opens without a password and has pages; always checked | pypdf |
| `texto` | there is text to copy and search | pypdf |
| `fontes` | the fonts used by the pages are embedded | pypdf |
| `assinatura` | the signature is intact, made with the certificate's key, and the last one covers the whole file | pyHanko |
| `assinatura-confiavel` | everything in `assinatura`, and the certificate chains to one of `raizes` | pyHanko |
| `pdfa-1a` `1b` `2a` `2b` `2u` `3a` `3b` `3u` `4` `4e` `4f` | PDF/A conformance | veraPDF |
| `pdfua-1` `pdfua-2` | the PDF/UA rules a machine can check | veraPDF |

A glob that matches no file fails, because it usually means a PDF is no longer being built. PDF/A and PDF/UA need Java, which GitHub-hosted runners already have.

## Example

```
reprovado  exemplos/pdf/hash-duplo.pdf
  assinatura: a assinatura não corresponde ao conteúdo do arquivo
    causa: o hash foi calculado duas vezes: a assinatura guarda o SHA256 do hash, não o do arquivo. Costuma acontecer ao entregar um hash pronto a uma função que calcula o hash de novo
    regra: pyHanko: intact=False
  cumpre: abre
```

In English: *failed. The signature does not match the file: the hash was computed twice, so the signature holds the SHA-256 of the hash, not of the file. This usually happens when a finished hash is passed to a function that hashes again.*

This defect is real. Version 1.0.0 of [Kardec](https://github.com/arthurhrc/kardec), my PDF library for Go, signed files this way while its own tests passed.

## Limits

- Passing does not prove the document is right. It proves these promises hold, according to these tools.
- `assinatura` does not tell who signed: a self-signed certificate passes. Use `assinatura-confiavel` to check the origin.
- Certificate revocation is not looked up online, and timestamps are not validated.
- Some PDF/UA requirements need a person, such as whether an image description makes sense.
- `texto` passes if a single page has text. `fontes` looks at pages and the forms inside them, not at annotations.
- PDFs that need a password to open fail.

## The name

Jean Mabillon (1632-1707) was a French Benedictine monk. His *De re diplomatica* (1681) showed how to tell an authentic document from a forged one by examining the document itself.

## Tools

pyHanko (MIT) and pypdf (BSD) are installed at pinned versions with hashes. veraPDF (GPLv3+ or MPLv2+) runs as a separate program, downloaded from its official site and checked against a SHA-256.

MIT
