"""Validacao automatica de traducoes (bloqueios duros + avisos)."""
from __future__ import annotations

import re
from typing import List

from .config import load_glossary, personagem_info
from .mascarar import OPEN, CLOSE, VOICE_PREFIX_RE, TOKEN_RE

TAG_TOKEN_RE = re.compile(r"\[/?FFFF00\]")

# heuristicas de concordancia em primeira pessoa (avisos, nao bloqueios)
FEM_MASC = re.compile(
    r"\b(?:estou|sou|fiquei|me sinto|continuo|pare[cç]o|ando)\s+"
    r"(?:muito\s+|t[aã]o\s+|meio\s+|bem\s+|toda\s+|um pouco\s+)?"
    r"(pronto|sozinho|cansado|surpreso|assustado|animado|preparado|convencido|orgulhoso|"
    r"empolgado|ocupado|ferido|perdido|confuso|obrigado|aliviado|preocupado)\b",
    re.I,
)
MASC_FEM = re.compile(
    r"\b(?:estou|sou|fiquei|me sinto|continuo|pare[cç]o|ando)\s+"
    r"(?:muito\s+|t[aã]o\s+|meio\s+|bem\s+|toda\s+|um pouco\s+)?"
    r"(pronta|sozinha|cansada|surpresa|assustada|animada|preparada|convencida|orgulhosa|"
    r"empolgada|ocupada|ferida|perdida|confusa|obrigada|aliviada|preocupada)\b",
    re.I,
)
MOJIBAKE_RX = re.compile(r"Ã[\u0080-\u00BF]|Â[\u0080-\u00BF]|â€|ðŸ|\ufffd")
EU_MESMO_F = re.compile(r"\b(?:eu mesma|eu pr[oó]pria)\b", re.I)
EU_MESMO_M = re.compile(r"\b(?:eu mesmo|eu pr[oó]prio)\b", re.I)
PT_PT_RX = re.compile(r"\b(?:protector|ecr[aã]|autocarro|comboio|pequeno-almo[cç]o|telem[oó]vel|frigor[ií]fico)\b", re.I)
EN_RESIDUE_RX = re.compile(
    r"\b(?:the|you|your|and|with|this|that|what|have|will|from|they|them|are|was|were|for|not|but|"
    r"his|her|she|him|who|why|how|all|can|just|got)\b",
    re.I,
)


def _sem_prefixo(texto: str) -> str:
    pm = VOICE_PREFIX_RE.match(texto or "")
    return texto[len(pm.group(1)):] if pm else (texto or "")


def validate(source: str, pt: str, speaker: str = "", genero: str = "") -> dict:
    g = load_glossary()
    erros: List[str] = []
    avisos: List[str] = []
    src = source or ""
    out = pt or ""

    if not out.strip():
        return {"erros": ["traducao vazia"], "avisos": []}
    if "\n" in out or "\r" in out or "\t" in out:
        erros.append("quebra de linha/tab na traducao")
    if MOJIBAKE_RX.search(out):
        avisos.append("possivel mojibake/caractere invalido")

    # prefixo de voz
    pm = VOICE_PREFIX_RE.match(src)
    prefix = pm.group(1) if pm else ""
    if prefix and not out.startswith(prefix):
        erros.append("prefixo de voz ausente ou alterado")
    body_src = src[len(prefix):]
    body_out = out[len(prefix):] if (prefix and out.startswith(prefix)) else out

    # tags de cor: mesma sequencia e mesma quantidade
    if TAG_TOKEN_RE.findall(body_src) != TAG_TOKEN_RE.findall(body_out):
        erros.append("tags [FFFF00] diferentes da origem")
    if body_out.count(OPEN) != body_src.count(OPEN) or body_out.count(CLOSE) != body_src.count(CLOSE):
        erros.append("quantidade de tags de cor diferente")

    # proibicoes do glossario e artefatos
    for item in g.get("proibidos", []):
        rx = item["regex"]
        flags = re.I if not rx.lstrip().startswith("(?") else 0
        if flags:
            rx_c = "(?i)" + rx
        else:
            rx_c = rx
        if re.search(rx_c, out):
            erros.append("proibido: %s (%s)" % (item["motivo"], item.get("regex", "")[:40]))
            break
    if "**" in out or "__" in out:
        erros.append("marcador de enfase markdown residual")
    if TOKEN_RE.search(out) or "[[" in out or "]]" in out or "{{" in out or "}}" in out:
        erros.append("marcador de placeholder residual")
    if out.strip() != out or "  " in out:
        avisos.append("espacos duplicados ou nas bordas")
    if "..." in body_src and "..." not in body_out and "…" not in body_out:
        avisos.append("reticencias do original ausentes")
    if body_src.count("!") > body_out.count("!") and body_src.count("!") >= 2:
        avisos.append("exclamacoes repetidas reduzidas")
    if body_src.count("?") > body_out.count("?") and body_src.count("?") >= 2:
        avisos.append("interrogacoes repetidas reduzidas")

    # comprimento (heuristica)
    ls, lo = len(body_src), len(body_out)
    limite = max(int(ls * 2.2), ls + 40)
    if lo > limite:
        avisos.append("traducao bem maior que o original (%d -> %d)" % (ls, lo))

    # heuristicas de genero
    info = personagem_info(speaker) if speaker else {"genero": genero}
    gen = genero or info.get("genero", "")
    corpo = _sem_prefixo(body_out)
    if gen == "f":
        m = FEM_MASC.search(corpo) or EU_MESMO_M.search(corpo)
        if m:
            avisos.append("possivel masculino para falante feminina: %r" % m.group(0))
    elif gen == "m":
        m = MASC_FEM.search(corpo) or EU_MESMO_F.search(corpo)
        if m:
            avisos.append("possivel feminino para falante masculino: %r" % m.group(0))

    if PT_PT_RX.search(corpo):
        avisos.append("possivel portugues europeu: %r" % PT_PT_RX.search(corpo).group(0))
    # residuo de ingles: ignora nomes que decidimos manter e tags
    limpo = TAG_TOKEN_RE.sub("", corpo)
    for nome in g.get("manter", []):
        limpo = re.sub(r"(?<![A-Za-z])" + re.escape(nome) + r"(?![A-Za-z])", "", limpo, flags=re.I)
    limpo = VOICE_PREFIX_RE.sub("", limpo)
    if len(EN_RESIDUE_RX.findall(limpo)) >= 2:
        avisos.append("possivel residuo de ingles")
    if re.search(r"[A-Za-z]", body_src) and not re.search(r"[A-Za-zÀ-ÿ]", corpo):
        avisos.append("traducao sem letras")

    return {"erros": erros, "avisos": avisos}
