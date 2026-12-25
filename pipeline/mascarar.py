"""Protecao deterministica de nomes/termos e tags de cor.

Estrategia:
- Trecho colorido cujo conteudo seja um termo do glossario vira um marcador unico
  que ja guarda a forma final com as tags coloridas.
- Os demais trechos coloridos viram **...** (enfase em markdown) e sao convertidos
  de volta para [FFFF00]...[/FFFF00] depois da traducao.
- Nomes/termos do glossario viram marcadores tipados por genero/numero:
    [M#]  masculino singular   [F#]  feminino singular
    [MP#] masculino plural     [FP#] feminino plural
    [P#]  nome/lugar invariável (sem exigencia de concordancia)
  O modelo so precisa copiar o marcador; o texto canonico e restaurado por codigo.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List

from .config import load_glossary, load_characters, nome_canonico_personagem

OPEN = "[FFFF00]"
CLOSE = "[/FFFF00]"
VOICE_PREFIX_RE = re.compile(r"^(#[^#]+#)")
TAG_TOKEN_RE = re.compile(r"\[/?FFFF00\]")
TAG_SPAN_RE = re.compile(r"\[FFFF00\](.*?)\[/FFFF00\]", re.S)
TOKEN_RE = re.compile(r"\[(MP|FP|M|F|P)(\d+)\]")
# compatibilidade com o nome antigo
ANY_MARKER_RE = TOKEN_RE

PLACES_SEM_ARTIGO = {"sequin land", "scuttle town", "ammo town"}
FEM_HEAD = {
    "ilha", "cidade", "masmorra", "vila", "floresta", "fábrica", "torre",
    "lâmina", "pistola", "sultana", "imperatriz", "magia", "caravana",
    "bola", "poção", "cimitarra", "esfera", "gênia", "gênias", "meia-gênia",
    "meias-gênias", "lâmpada", "garota",
}
MASC_HEAD = {
    "palácio", "templo", "labirinto", "túmulo", "covil", "barão", "tecno",
    "mestre", "prefeito", "tio", "equipamento", "chapéu", "rei",
    "feiticeiro", "mapa", "porta-coração", "polvo", "totem",
    "canhão", "medalhão",
}
MASC_PLURAL = {"polvos", "porta-corações"}
FEM_PLURAL = {"almas", "catacumbas", "botas", "gênias", "meias-gênias"}
MASC_PLURAL_FIXO = {"campos dos espantalhos", "esgotos reais"}
FEM_PLURAL_FIXO = {"almas perdidas", "catacumbas perdidas"}


def _adapt_case(matched: str, target: str) -> str:
    letters = [c for c in matched if c.isalpha()]
    if letters and matched.isupper():
        return target.upper()
    if matched[:1].isupper() and any(c.islower() for c in matched):
        if target[:1].islower():
            return target[:1].upper() + target[1:]
    return target


def tipo_do_valor(valor: str) -> str:
    """Decide M/F/MP/FP/P para o valor canonico que sera restaurado."""
    plain = TAG_TOKEN_RE.sub("", valor).strip()
    low = plain.lower()
    chars = load_characters()
    canon = nome_canonico_personagem(plain)
    # especies / duplas com tratamento especial
    if low in ("tinkerbats", "cacklebats"):
        return "MP"
    if low in ("tinkerbat", "cacklebat"):
        return "M"
    if low == "twitch & vinegar":
        return "FP"
    if canon in chars:
        gen = chars[canon].get("genero", "")
        if gen in ("f", "m"):
            return {"f": "F", "m": "M"}[gen]
        # genero do personagem nao confirmado: cai nas heuristicas gramaticais abaixo
    if low in PLACES_SEM_ARTIGO:
        return "P"
    head = plain.split()[0].lower() if plain.split() else ""
    if low in FEM_PLURAL_FIXO or low.endswith(" perdidas") or head in FEM_PLURAL:
        return "FP"
    if low in MASC_PLURAL_FIXO or head in MASC_PLURAL:
        return "MP"
    if head in FEM_HEAD:
        return "F"
    if head in MASC_HEAD:
        return "M"
    if low in ("almas", "catacumbas"):
        return "FP"
    if low in ("campos", "esgotos"):
        return "MP"
    return "P"


@dataclass
class MaskedText:
    source: str
    prefix: str = ""
    body: str = ""
    masked: str = ""
    expected: List[str] = field(default_factory=list)
    tokens: List[str] = field(default_factory=list)
    bold_pairs: int = 0
    full_glossary_spans: int = 0


class Protector:
    def __init__(self):
        g = load_glossary()
        self.keep = list(g.get("manter", []))
        self.translate = {item["en"]: item["pt"] for item in g.get("traduzir", [])}
        self.lookup = {}
        for n in self.keep:
            self.lookup[n.lower()] = ("keep", n)
        for en, pt in self.translate.items():
            self.lookup[en.lower()] = ("translate", pt)
        self.names = sorted(self.lookup, key=len, reverse=True)
        self.rx = re.compile(
            r"(?<![A-Za-z0-9])(?:" + "|".join(re.escape(n) for n in self.names) + r")(?![A-Za-z0-9])",
            re.IGNORECASE,
        )

    def _resolve(self, matched: str) -> str:
        kind, value = self.lookup[matched.lower()]
        if kind == "keep":
            return matched
        return _adapt_case(matched, value)

    def _resolve_exact(self, text: str):
        item = self.lookup.get(text.strip().lower())
        if item is None or text != text.strip():
            return None
        kind, value = item
        if kind == "keep":
            return text
        return _adapt_case(text, value)

    def _marker(self, expected: List[str], tokens: List[str], value: str) -> str:
        tipo = tipo_do_valor(value)
        tok = "[%s%d]" % (tipo, len(expected))
        expected.append(value)
        tokens.append(tok)
        return tok

    def protect(self, source: str) -> MaskedText:
        pm = VOICE_PREFIX_RE.match(source)
        prefix = pm.group(1) if pm else ""
        body = source[len(prefix):]
        expected: List[str] = []
        tokens: List[str] = []
        full_spans = 0

        # 1) trechos coloridos que sao inteiramente um termo canonico
        def _tag_sub(m):
            nonlocal full_spans
            inner = m.group(1)
            resolved = self._resolve_exact(inner)
            if resolved is not None:
                full_spans += 1
                return self._marker(expected, tokens, OPEN + resolved + CLOSE)
            return m.group(0)

        step1 = TAG_SPAN_RE.sub(_tag_sub, body)
        # 2) demais trechos coloridos viram enfase markdown
        bold_pairs = step1.count(OPEN)
        if step1.count(CLOSE) != bold_pairs:
            raise ValueError("tags de cor desbalanceadas na origem: %r" % source)
        step2 = step1.replace(OPEN, "**").replace(CLOSE, "**")
        if step2.count("**") != 2 * bold_pairs:
            raise ValueError("enfase markdown colidiu com ** existente: %r" % source)
        # 3) nomes/termos fora dos trechos ja protegidos
        step3 = self.rx.sub(lambda m: self._marker(expected, tokens, self._resolve(m.group(0))), step2)

        # 4) renumera os marcadores na ordem em que aparecem no texto
        order = []
        for m in TOKEN_RE.finditer(step3):
            i = int(m.group(2))
            if i not in order:
                order.append(i)
        if any(i != pos for pos, i in enumerate(order)):
            tokens_old = list(tokens)
            remap = {old: new for new, old in enumerate(order)}
            step3 = TOKEN_RE.sub(lambda m: "[%s%d]" % (m.group(1), remap[int(m.group(2))]), step3)
            expected = [expected[i] for i in order]
            tokens = _renumerar_tokens(tokens_old, order)
        return MaskedText(source=source, prefix=prefix, body=body, masked=step3,
                          expected=expected, tokens=tokens, bold_pairs=bold_pairs,
                          full_glossary_spans=full_spans)


def _renumerar_tokens(tokens_old: List[str], order: List[int]) -> List[str]:
    out = []
    for new, old in enumerate(order):
        m = TOKEN_RE.fullmatch(tokens_old[old])
        out.append("[%s%d]" % (m.group(1), new))
    return out


def limpar_saida_modelo(text: str) -> str:
    text = (text or "").strip()
    text = re.sub(r"\s*\r?\n\s*", " ", text)
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


def restore_output(raw: str, tokens: List[str], expected: List[str], bold_pairs: int):
    """Restaura marcadores tipados e enfase. Retorna (texto, lista_de_erros)."""
    errors: List[str] = []
    text = limpar_saida_modelo(raw)
    if not text:
        return "", ["resposta vazia"]
    if len(tokens) != len(expected):
        return "", ["erro interno: tokens e valores com tamanhos diferentes"]

    found = [m.group(0) for m in TOKEN_RE.finditer(text)]
    for tok in tokens:
        n = found.count(tok)
        if n != 1:
            errors.append("marcador %s ocorre %d vez(es)" % (tok, n))
    unknown = sorted(set(found) - set(tokens))
    if unknown:
        errors.append("marcadores inventados: %s" % unknown)
    if re.search(r"\{\{|\}\}|\[\[|\]\]", text):
        errors.append("marcador malformado na resposta")
    if errors:
        return "", errors

    val = dict(zip(tokens, expected))
    text = TOKEN_RE.sub(lambda m: val[m.group(0)], text)

    if TOKEN_RE.search(text) or "[[" in text or "]]" in text or "{{" in text or "}}" in text:
        errors.append("marcador residual apos restauracao")
        return "", errors

    if "**" in text:
        if bold_pairs == 0:
            errors.append("o modelo adicionou ** onde nao havia enfase")
            return "", errors
        if text.count("**") != 2 * bold_pairs:
            errors.append("quantidade de ** diferente do esperado (%d)" % bold_pairs)
            return "", errors
        if re.search(r"\*\*\s*\*\*", text):
            errors.append("enfase ** vazia")
            return "", errors
        out = []
        open_next = True
        for part in re.split(r"(\*\*)", text):
            if part == "**":
                out.append(OPEN if open_next else CLOSE)
                open_next = not open_next
            else:
                out.append(part)
        text = "".join(out)
    elif bold_pairs > 0:
        errors.append("o modelo removeu a enfase **")
        return "", errors

    if "**" in text:
        errors.append("marcador de enfase residual")
        return "", errors
    return text, errors
