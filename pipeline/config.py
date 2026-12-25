"""Configuracao canonica: caminhos por idioma, glossario, personagens e modelo.

O idioma/locale e escolhido pela variavel de ambiente SHANTAE_LOCALE
(padrao: pt-BR). Todos os arquivos linguisticos ficam em locales/<locale>/.
O arquivo original do jogo pode ser apontado por SHANTAE_ORIGINAL_DATA.
"""
from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

DEFAULT_LOCALE = "pt-BR"
LOCALE = os.environ.get("SHANTAE_LOCALE", DEFAULT_LOCALE).strip() or DEFAULT_LOCALE

ROOT = Path(__file__).resolve().parent.parent
LOCALES_DIR = ROOT / "locales"
LOCALE_DIR = LOCALES_DIR / LOCALE

CONFIG_DIR = LOCALE_DIR / "config"
DATA_DIR = LOCALE_DIR / "data"
SAIDAS_DIR = LOCALE_DIR / "out"
REPORTS_DIR = LOCALE_DIR / "reports"
FONTS_DIR = LOCALE_DIR / "fonts"
DIST_DIR = ROOT / "dist" / LOCALE

CSV_PATH = LOCALE_DIR / "editar_traducao.csv"
LEIA_ME_TEMPLATE = LOCALE_DIR / "LEIA-ME.txt"

ORIGINAL_DATA = Path(os.environ.get(
    "SHANTAE_ORIGINAL_DATA",
    str(ROOT / "original files" / "ShantaeCurse.data"),
))

GLOSSARIO_PATH = CONFIG_DIR / "glossario.json"
PERSONAGENS_PATH = CONFIG_DIR / "personagens.json"
OVERRIDES_PATH = CONFIG_DIR / "overrides.json"
ESTILO_PATH = CONFIG_DIR / "estilo.md"
UNIDADES_PATH = DATA_DIR / "unidades.jsonl"
PILOTO_PATH = DATA_DIR / "piloto.jsonl"
FINAL_PATH = DATA_DIR / "traducao_final.jsonl"
RESULTADO_PATH = SAIDAS_DIR / "traducao_completa.jsonl"

DATA_FILE = "ShantaeCurse.%s.data" % LOCALE
PATCH_FILE = "patch.json"
SUMMARY_FILE = "resumo_patch.json"

TEXT_FILES = [
    "Conversations.text",
    "Desktop.text",
    "ShantaeCurse.text",
    "BossInfo.text",
    "InventoryDescriptions.text",
    "pc.text",
    "SaveInfo.text",
    "ShopText.text",
]

ENGLISH_HASH = 0xD4BB6204
COL_PERSONAGEM_SHANTAE = "4cb1935f"
COL_PERSONAGEM_OUTROS = "bca6da7e"

MODELO_PADRAO = "translategemma:12b"
OLLAMA_URL_PADRAO = "http://127.0.0.1:11434/api/chat"


def ensure_dirs() -> None:
    for d in (DATA_DIR, SAIDAS_DIR, REPORTS_DIR, DIST_DIR):
        d.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=None)
def load_glossary() -> dict:
    return json.loads(GLOSSARIO_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=None)
def load_characters() -> dict:
    raw = json.loads(PERSONAGENS_PATH.read_text(encoding="utf-8"))
    return raw["personagens"]


@lru_cache(maxsize=None)
def load_overrides() -> dict:
    if not OVERRIDES_PATH.exists():
        return {}
    raw = json.loads(OVERRIDES_PATH.read_text(encoding="utf-8"))
    return dict(raw.get("overrides", {}))


def override_para(unit_id: str):
    """Procura override por id completo ou por prefixo Arquivo:indice."""
    ov = load_overrides()
    if unit_id in ov:
        return ov[unit_id]
    parts = unit_id.split(":")
    if len(parts) >= 2:
        pref = "%s:%s" % (parts[0], parts[1])
        if pref in ov:
            return ov[pref]
    return None


def personagem_info(nome: str) -> dict:
    chars = load_characters()
    if nome in chars:
        return chars[nome]
    alvo = (nome or "").strip().lower()
    for canon, info in chars.items():
        for a in [canon] + list(info.get("aliases", [])):
            if a.strip().lower() == alvo:
                return info
    return {"genero": "", "aliases": [], "voz": ""}


def nome_canonico_personagem(nome: str) -> str:
    chars = load_characters()
    if nome in chars:
        return nome
    alvo = (nome or "").strip().lower()
    for canon, info in chars.items():
        for a in [canon] + list(info.get("aliases", [])):
            if a.strip().lower() == alvo:
                return canon
    return nome or ""
