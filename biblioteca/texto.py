"""Prepara o texto de uma obra para a leitura no app.

1. limpar_gutenberg(): tira o cabeçalho e o rodapé de licença do Projeto Gutenberg e
   junta as linhas quebradas (o arquivo vem com quebra a cada ~70 letras).
2. dividir_capitulos(): acha os títulos dos capítulos ("CAPITULO I", "CAPÍTULO PRIMEIRO",
   "XXIII"...). Se a obra não tiver capítulos reconhecíveis, divide em partes de tamanho parecido.
"""

import re

INICIO = re.compile(r"^\*\*\*\s*START OF (THE|THIS) PROJECT GUTENBERG.*$", re.IGNORECASE | re.MULTILINE)
FIM = re.compile(r"^\*\*\*\s*END OF (THE|THIS) PROJECT GUTENBERG.*$", re.IGNORECASE | re.MULTILINE)
PRODUZIDO = re.compile(r"^(Produced by|E-text prepared by|Transcriber'?s? note|Nota de transcri)", re.IGNORECASE)

ROMANO = r"[IVXLCDM]+"
ORDINAL = (r"(PRIMEIRO|SEGUNDO|TERCEIRO|QUARTO|QUINTO|SEXTO|S[EÉ]TIMO|OITAVO|NONO|D[EÉ]CIMO|UND[EÉ]CIMO|"
           r"DUOD[EÉ]CIMO|VIG[EÉ]SIMO|TRIG[EÉ]SIMO|QUADRAG[EÉ]SIMO|QUINQUAG[EÉ]SIMO|SEXAG[EÉ]SIMO|"
           r"SEPTUAG[EÉ]SIMO|OCTOG[EÉ]SIMO|NONAG[EÉ]SIMO|CENT[EÉ]SIMO|ÚLTIMO|ULTIMO|UNICO|ÚNICO)")
# "CAPÍTULO X ..." (forma preferida) e, só nos livros sem essa palavra, números romanos soltos ("XXIII").
COM_PALAVRA = re.compile(
    rf"^(CAP[IÍ]TULO|Cap[ií]tulo|CAPITULO)\s+({ROMANO}|\d+|{ORDINAL}(\s+{ORDINAL})?)\b[.:—-]?.{{0,80}}$", re.IGNORECASE)
SO_ROMANO = re.compile(rf"^({ROMANO})\s*[.:—-]?\s*$|^([IVXLCDM]{{2,}}|[IVX])\s*[.:—-]\s+\S.{{0,70}}$")
TAMANHO_PARTE = 12000  # letras por parte quando a obra não tem capítulos


def limpar_gutenberg(bruto):
    texto = bruto.replace("\r\n", "\n").replace("\r", "\n").lstrip("﻿")
    inicio, fim = INICIO.search(texto), FIM.search(texto)
    if inicio:
        texto = texto[inicio.end():]
    if fim:
        fim = FIM.search(texto)
        texto = texto[:fim.start()] if fim else texto
    paragrafos = []
    for bloco in re.split(r"\n\s*\n", texto):
        linhas = [linha.strip() for linha in bloco.split("\n") if linha.strip()]
        if not linhas or PRODUZIDO.match(linhas[0]):
            continue
        paragrafo = " ".join(linhas)
        paragrafo = re.sub(r"[\u0080-\u009f]", "", paragrafo)  # caracteres de controle de arquivos mal convertidos
        paragrafo = re.sub(r"\s+", " ", paragrafo).replace("_", "").strip()  # _itálico_ do Gutenberg
        paragrafos.append(paragrafo)
    return "\n\n".join(paragrafos)


def eh_titulo(paragrafo, padrao=COM_PALAVRA):
    return len(paragrafo) <= 90 and bool(padrao.match(paragrafo))


def subtitulo(paragrafo):
    """Linha curta logo depois do "CAPITULO X" que é o nome do capítulo (ex.: "DO TITULO")."""
    if len(paragrafo) > 70 or paragrafo.startswith(("—", "-", '"', "«", "“")):
        return False
    return paragrafo.isupper() or not paragrafo.endswith((".", "!", "?", "…", ":", ";", ","))


def dividir_capitulos(texto):
    """Lista de (título, texto). O texto de cada capítulo tem parágrafos separados por linha em branco."""
    paragrafos = [p for p in texto.split("\n\n") if p.strip()]
    titulos = [i for i, p in enumerate(paragrafos) if eh_titulo(p)]
    if len(titulos) < 3:
        titulos = [i for i, p in enumerate(paragrafos) if eh_titulo(p, SO_ROMANO)]
    if len(titulos) >= 3:
        capitulos = []
        abertura = paragrafos[:titulos[0]]
        if sum(len(p) for p in abertura) > 1500:
            capitulos.append(("Abertura", abertura))
        for n, i in enumerate(titulos):
            fim = titulos[n + 1] if n + 1 < len(titulos) else len(paragrafos)
            nome, corpo = paragrafos[i].strip(" .—-"), paragrafos[i + 1:fim]
            if corpo and subtitulo(corpo[0]) and len(corpo) > 1:
                nome, corpo = f"{nome} · {corpo[0].strip()}", corpo[1:]
            if corpo:
                capitulos.append((nome, corpo))
        return [(nome[:200], "\n\n".join(corpo)) for nome, corpo in capitulos]
    # Sem capítulos reconhecíveis: partes de tamanho parecido, sem cortar parágrafo.
    partes, atual, tamanho = [], [], 0
    for p in paragrafos:
        atual.append(p)
        tamanho += len(p)
        if tamanho >= TAMANHO_PARTE:
            partes.append(atual)
            atual, tamanho = [], 0
    if atual:
        partes.append(atual)
    return [(f"Parte {n}", "\n\n".join(parte)) for n, parte in enumerate(partes, start=1)]
