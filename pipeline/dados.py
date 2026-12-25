"""Leitura do arquivo original 1.03 e montagem das unidades de traducao."""
from __future__ import annotations

import hashlib
import json
import re
import struct
import zlib
from collections import Counter, OrderedDict
from pathlib import Path

from .config import (
    ORIGINAL_DATA, TEXT_FILES, ENGLISH_HASH, COL_PERSONAGEM_OUTROS,
    COL_PERSONAGEM_SHANTAE, load_characters,
)

try:
    from .databuild import load_index, inflate_raw
    from .volbuild import parse_vol, read_entry
    from .textformat import TextFile
except Exception as exc:  # pragma: no cover
    raise SystemExit("Nao foi possivel importar os modulos de formato na raiz: %s" % exc)

ORIGINAL_SIZE = 434481614
ORIGINAL_SHA256 = "5e214de3cf59df82ede424e9c1da6f708dfae862466b72e91105d2ae3eb13cc1"

SUFFIX_RE = re.compile(
    r"_(?:Shy|Upset|Full|Playful|Angry|Princess|Happy|Sassy|Shocked|Worried|Sad|"
    r"Naked|Chained|Alt\d*|Other|Camp|Bikini|Glasses)$"
)
VOICE_PREFIX_RE = re.compile(r"^(#[^#]+#)")

# Retrato/base -> (nome canonico, genero)
BASE_MAP = {
    "Risky": ("Risky Boots", "f"),
    "Rotty": ("Rottytops", "f"),
    "HipsterRotty": ("Rottytops", "f"),
    "Sky": ("Sky", "f"),
    "Ma": ("Ma", "f"),
    "Twitch": ("Twitch", "f"),
    "TwitchCamp": ("Twitch", "f"),
    "TwitchBikini": ("Twitch", "f"),
    "Vinegar": ("Vinegar", "f"),
    "VinegarCamp": ("Vinegar", "f"),
    "VinegarBikini": ("Vinegar", "f"),
    "Bolo": ("Bolo", "m"),
    "BoloGlasses": ("Bolo", "m"),
    "Mimic": ("Mimic", "m"),
    "AmmoBaron": ("Ammo Baron", "m"),
    "SquidBaron": ("Squid Baron", "m"),
    "PirateMaster": ("Pirate Master", "m"),
    "BranSon": ("Bran-Son", "m"),
    "Abner": ("Abner", "m"),
    "Poe": ("Poe", "m"),
    "Mayor": ("Mayor Scuttlebutt", "m"),
    "BarracudaJoe": ("Barracuda Joe", "m"),
    "Pa": ("Pa", "m"),
    "ShadowDad": ("ShadowDad", "m"),
    "Salesman": ("Salesman", "m"),
    "Wrench": ("Wrench", "m"),
    "Squidsmith": ("Squidsmith", "f"),
    "squidsmithNoSquids": ("Squidsmith", "f"),
    "squidSmithNoSquids": ("Squidsmith", "f"),
    "squidSmith": ("Squidsmith", "f"),
    # genero nao confirmado / criaturas
    "Chief": ("Chief", ""),
    "Hexer": ("Hexer", ""),
    "Weaponlord": ("Weaponlord", ""),
    "PalaceGuard": ("Palace Guard", ""),
    "Librarian": ("Librarian", ""),
    "Tinkerbat": ("Tinkerbat", ""),
    "Cacklebat": ("Cacklebat", ""),
}

VOICE_N_MAP = [
    ("ammo_baron", "Ammo Baron"),
    ("squidbaron", "Squid Baron"),
    ("pirate_master", "Pirate Master"),
    ("piratemaster", "Pirate Master"),
    ("barracuda_joe", "Barracuda Joe"),
    ("tinkerbats", "Tinkerbat"),
    ("rottytops", "Rottytops"),
    ("bran_son", "Bran-Son"),
    ("branson", "Bran-Son"),
    ("squidsmith", "Squidsmith"),
    ("shadowdad", "ShadowDad"),
    ("bolo", "Bolo"),
    ("sky", "Sky"),
    ("risky", "Risky Boots"),
    ("mimic", "Mimic"),
    ("mayor", "Mayor Scuttlebutt"),
    ("poe", "Poe"),
    ("abner", "Abner"),
    ("hexer", "Hexer"),
    ("wrench", "Wrench"),
    ("chief", "Chief"),
    ("twitch", "Twitch"),
    ("vinegar", "Vinegar"),
    ("cacklebat", "Cacklebat"),
    ("tinkerbat", "Tinkerbat"),
]


def _base_id(v: str) -> str:
    v = (v or "").strip()
    while True:
        nv = SUFFIX_RE.sub("", v)
        if nv == v:
            return v
        v = nv


def _from_map(raw: str):
    if not raw:
        return "", ""
    direct = BASE_MAP.get(raw)
    if direct:
        return direct
    b = _base_id(raw)
    if b in BASE_MAP:
        return BASE_MAP[b]
    # alguns rotulos de c9 nao seguem o padrao de sufixo (ex.: VinegarBikini_Happy)
    low = b.lower()
    for key, val in BASE_MAP.items():
        if low == key.lower() or low.startswith(key.lower()):
            return val
    return b, ""


def detectar_falante(tr: dict, ingles: str):
    """Retorna (personagem, genero, rotulo_bruto, origem)."""
    c9 = (tr.get(COL_PERSONAGEM_SHANTAE) or "").strip()
    c7 = (tr.get(COL_PERSONAGEM_OUTROS) or "").strip()
    if c9.lower().startswith("shantae"):
        return "Shantae", "f", c9, "c9"
    if c7:
        name, gen = _from_map(c7)
        return name, gen, c7, "c7"
    if c9:
        # c9 tambem carrega retratos de outros personagens e, as vezes, opcoes de menu
        low = c9.lower()
        if low == "option" or "option" in low or "flipcoin" in low:
            pass
        else:
            name, gen = _from_map(c9)
            # so aceita se o base id for conhecido (evita transformar flags em personagem)
            if name in load_characters():
                return name, gen, c9, "c9"
    # fallback por prefixo de voz
    pm = VOICE_PREFIX_RE.match(ingles or "")
    if pm:
        pref = pm.group(1)
        if pref.startswith("#vo_s_"):
            return "Shantae", "f", pref, "voz"
        if pref.startswith("#vo_n_"):
            rest = pref[len("#vo_n_"):]
            for key, name in VOICE_N_MAP:
                if rest.startswith(key + "_") or rest == key:
                    info = load_characters().get(name, {})
                    return name, info.get("genero", ""), pref, "voz"
    return "", "", "", ""


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk_size)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def validar_original(path: Path = ORIGINAL_DATA) -> dict:
    if not path.exists():
        raise SystemExit("Arquivo original nao encontrado: %s" % path)
    size = path.stat().st_size
    if size != ORIGINAL_SIZE:
        raise SystemExit("Tamanho do original diferente do esperado: %d != %d" % (size, ORIGINAL_SIZE))
    sha = sha256_file(path)
    if sha != ORIGINAL_SHA256:
        raise SystemExit("SHA-256 do original diferente do esperado: %s" % sha)
    return {"path": str(path), "tamanho": size, "sha256": sha}


def _group_of(groups, idx):
    for k in range(len(groups) - 1):
        if groups[k] <= idx < groups[k + 1]:
            return k
    return 0


def _trunc(s: str, n: int = 170) -> str:
    s = " ".join((s or "").split())
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def montar_unidades(verbose: bool = True):
    meta = validar_original()
    raw = ORIGINAL_DATA.read_bytes()
    names, A, C, D, E = load_index(raw)
    bi = names.index("Boot.vol")
    boot = inflate_raw(raw[E[bi]:E[bi] + C[bi]])
    _h, entries = parse_vol(boot)
    ent = {e["name"]: e for e in entries}

    units = []
    for fname in TEXT_FILES:
        if fname not in ent:
            raise SystemExit("Arquivo nao encontrado no Boot.vol: " + fname)
        raw_text = read_entry(boot, ent[fname])
        tf = TextFile(raw_text)
        col_en = tf.lang_hashes.index(ENGLISH_HASH)
        col_by_hash = {("%08x" % h): j for j, h in enumerate(tf.lang_hashes)}
        col_c7 = col_by_hash.get(COL_PERSONAGEM_OUTROS)
        col_c9 = col_by_hash.get(COL_PERSONAGEM_SHANTAE)

        file_units = []
        for idx, (key_hash, offs) in enumerate(tf.records):
            en = tf.string_at(offs[col_en]) or ""
            if not en:
                continue
            tr = {}
            if col_c7 is not None:
                tr[COL_PERSONAGEM_OUTROS] = tf.string_at(offs[col_c7]) or ""
            if col_c9 is not None:
                tr[COL_PERSONAGEM_SHANTAE] = tf.string_at(offs[col_c9]) or ""
            personagem, genero, raw_label, origem = ("", "", "", "")
            if fname == "Conversations.text":
                personagem, genero, raw_label, origem = detectar_falante(tr, en)
            unit = {
                "id": "%s:%04d:%s" % (fname.split(".")[0], idx, "%08x" % key_hash),
                "arquivo": fname,
                "indice": idx,
                "chave": "%08x" % key_hash,
                "grupo": _group_of(tf.groups, idx),
                "ingles": en,
                "personagem": personagem,
                "genero": genero,
                "rotulo_bruto": raw_label,
                "origem_falante": origem,
                "prefixo_voz": (VOICE_PREFIX_RE.match(en).group(1) if VOICE_PREFIX_RE.match(en) else ""),
                "contexto_anterior": "",
                "contexto_posterior": "",
            }
            file_units.append(unit)

        # contexto: falas vizinhas dentro do mesmo grupo (apenas conversas)
        if fname == "Conversations.text":
            by_group = OrderedDict()
            for u in file_units:
                by_group.setdefault(u["grupo"], []).append(u)
            for grp in by_group.values():
                for j, u in enumerate(grp):
                    if j > 0:
                        p = grp[j - 1]
                        rot = p["personagem"] or "?"
                        u["contexto_anterior"] = "%s: %s" % (rot, _trunc(p["ingles"]))
                    if j + 1 < len(grp):
                        n = grp[j + 1]
                        rot = n["personagem"] or "?"
                        u["contexto_posterior"] = "%s: %s" % (rot, _trunc(n["ingles"]))
        units.extend(file_units)
        if verbose:
            print("  %-28s %5d unidades" % (fname, len(file_units)))
    return units, meta


def carregar_unidades(path=None):
    from .config import UNIDADES_PATH
    p = Path(path or UNIDADES_PATH)
    with open(p, "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def carregar_jsonl(path):
    with open(path, "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def salvar_jsonl(path, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
