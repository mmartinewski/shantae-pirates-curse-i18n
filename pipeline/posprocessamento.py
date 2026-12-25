"""Ajustes deterministicos leves depois da traducao (sem alterar sentido)."""
from __future__ import annotations

import re

from .mascarar import OPEN, CLOSE, TAG_SPAN_RE, VOICE_PREFIX_RE

LOC_F = r"(?:Ilha|Cidade|Masmorra|Vila|Floresta|Fábrica|Torre)"

_PREP_RX = [
    (re.compile(r"(?i)\b(de)(\s+)(\[FFFF00\])?(" + LOC_F + r")\b"),
     lambda m: ("Da" if m.group(1)[:1].isupper() else "da") + m.group(2) + (m.group(3) or "") + m.group(4)),
    (re.compile(r"(?i)\b(em)(\s+)(\[FFFF00\])?(" + LOC_F + r")\b"),
     lambda m: ("Na" if m.group(1)[:1].isupper() else "na") + m.group(2) + (m.group(3) or "") + m.group(4)),
    (re.compile(r"(?i)\b(para)(\s+)(\[FFFF00\])?(" + LOC_F + r")\b"),
     lambda m: ("Para a" if m.group(1)[:1].isupper() else "para a") + m.group(2) + (m.group(3) or "") + m.group(4)),
]


def ajustar_contracoes_lugares(texto: str) -> str:
    """Corrige 'de Ilha ...' -> 'da Ilha ...', 'em Cidade ...' -> 'na Cidade ...' etc."""
    out = texto
    for rx, repl in _PREP_RX:
        out = rx.sub(repl, out)
    return out


def ajustar_pontuacao_tags(source_body: str, pt_body: str) -> str:
    """Se o modelo colocou pontuacao final dentro de uma tag colorida que nao a tinha
    na origem (ex.: [RECRUTAS...]), move a pontuacao para fora da tag."""
    src_spans = TAG_SPAN_RE.findall(source_body or "")
    matches = list(TAG_SPAN_RE.finditer(pt_body or ""))
    if not src_spans or len(src_spans) != len(matches):
        return pt_body
    out = []
    last = 0
    for k, m in enumerate(matches):
        out.append(pt_body[last:m.start()])
        inner = m.group(1)
        src_inner = src_spans[k].rstrip()
        pm = re.search(r"([.!?…,;:]+)$", inner)
        moved = ""
        if pm:
            p = pm.group(1)
            if not src_inner.endswith(p):
                inner = inner[:pm.start()].rstrip()
                moved = p
        out.append(OPEN + inner + CLOSE)
        last = m.end()
        if moved:
            rest = pt_body[last:]
            if rest.startswith(moved):
                moved = ""
            if moved:
                out.append(moved)
    out.append(pt_body[last:])
    return "".join(out)


def posprocessar(source: str, pt: str) -> str:
    pm = VOICE_PREFIX_RE.match(source or "")
    prefix = pm.group(1) if pm else ""
    src_body = source[len(prefix):] if prefix else (source or "")
    body = pt[len(prefix):] if (prefix and pt.startswith(prefix)) else pt
    body = ajustar_pontuacao_tags(src_body, body)
    body = ajustar_contracoes_lugares(body)
    return prefix + body
