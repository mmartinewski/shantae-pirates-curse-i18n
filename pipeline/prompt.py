"""Montagem do prompt para o TranslateGemma."""
from __future__ import annotations

from .config import personagem_info
from .mascarar import MaskedText

PROMPT_VERSAO = "v4"

OFFICIAL_HEADER = (
    "You are a professional English (en) to Brazilian Portuguese (pt-BR) translator. "
    "Your goal is to accurately convey the meaning and nuances of the original English text "
    "while adhering to Brazilian Portuguese grammar, vocabulary, and cultural sensitivities.\n"
    "Produce only the Brazilian Portuguese translation, without any additional explanations or commentary. "
    "Please translate the following English text into Brazilian Portuguese:"
)

REGRA_PLACEHOLDERS = (
    "- Placeholder tokens: [M#] = masculine singular noun/name, [F#] = feminine singular noun/name, "
    "[MP#] = masculine plural, [FP#] = feminine plural, [P#] = name/place/token without agreement "
    "requirements. Copy every placeholder token exactly as written, once each, in the correct position. "
    "Never translate, replace, remove, duplicate, or invent these tokens. Use articles and contractions "
    "that agree with the placeholder type (for example, de + feminine = da; de + masculine = do)."
)

REGRA_ENFASE = (
    "- Emphasis: the text contains pairs of ** around emphasized words. Keep exactly the same number "
    "of ** pairs around the corresponding translated words. Never remove, duplicate, or invent **. "
    "Keep the words inside each ** pair natural in Brazilian Portuguese."
)


def _linhas_contexto(u: dict, masked: MaskedText) -> list[str]:
    linhas = []
    if u["arquivo"] == "Conversations.text":
        nome = u.get("personagem") or ""
        gen = u.get("genero") or ""
        if nome:
            if gen == "f":
                linhas.append("- Speaker: %s (woman). Use feminine first-person agreement for the speaker." % nome)
            elif gen == "m":
                linhas.append("- Speaker: %s (man). Use masculine first-person agreement for the speaker." % nome)
            else:
                linhas.append("- Speaker: %s (gender not confirmed). Avoid unnecessary gender marking for the speaker." % nome)
            voz = personagem_info(nome).get("voz", "")
            if voz:
                linhas.append("- Voice: %s" % voz)
        else:
            linhas.append("- Speaker: unknown/unidentified (narration, item message, sign, or unidentified character). "
                          "Avoid unnecessary gender marking for the speaker.")
        # Na v4 as linhas vizinhas ficam fora do prompt: em falas curtas o modelo
        # chegava a traduzir a fala anterior no lugar da atual. O contexto continua
        # salvo em dados/unidades.jsonl para reparos pontuais.
        linhas.append("- Text type: in-game dialogue/subtitle. Translate only the English text given at the end; "
                      "preserve who is speaking and who is being referred to. Be natural and concise.")
    else:
        linhas.append("- Text type: menu, item, boss, save or shop string. Translate only the English text given "
                      "at the end. Keep it concise and natural for the game UI; do not add a final period if the "
                      "source has no final punctuation.")

    # Instrucoes condicionais: so menciona marcadores/enfase se existirem no texto.
    if masked.tokens:
        linhas.append(REGRA_PLACEHOLDERS)
    if masked.bold_pairs:
        linhas.append(REGRA_ENFASE)
    return linhas


def montar_prompt(u: dict, masked: MaskedText, lembrete: bool = False) -> str:
    ctx = "\n".join(_linhas_contexto(u, masked))
    lembrete_txt = ""
    if lembrete:
        avisos = []
        if masked.tokens:
            avisos.append("copy every bracketed placeholder token exactly once")
        if masked.bold_pairs:
            avisos.append("keep every ** pair")
        extra = (" You MUST " + " and ".join(avisos) + ".") if avisos else ""
        lembrete_txt = ("\nREMINDER:" + extra + " Do not add explanations, labels, quotes, or extra tokens. "
                        "Output only the translation.")
    # O contexto e as regras vem ANTES do cabecalho oficial de traducao.
    return ctx + lembrete_txt + "\n\n" + OFFICIAL_HEADER + "\n\n" + masked.masked
