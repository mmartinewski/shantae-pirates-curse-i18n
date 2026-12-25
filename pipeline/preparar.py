"""Gera dados/unidades.jsonl e dados/piloto.jsonl a partir do original 1.03.

Uso:
  python -m pipeline.preparar
"""
from __future__ import annotations

import json
import random
import re
from collections import Counter, OrderedDict

from .config import UNIDADES_PATH, PILOTO_PATH, REPORTS_DIR, ensure_dirs, load_characters
from .dados import montar_unidades, validar_original, salvar_jsonl

CREDITOS_SHANTAE = {
    4, 5, 6, 19, 20, 21, 22, 23, 24, 25, 26, 37, 38, 39, 40, 41,
    52, 53, 54, 55, 66, 67, 77, 78, 79, 93, 94, 95, 96, 97, 98, 99,
    111, 112, 113,
}

FP_RE = re.compile(
    r"\b(?:I'm|I am|I was|I can|I can't|I'll|I've|I feel|I just|I think|I know|I need|"
    r"I want|I have|I saved|I made|I got|my|me)\b", re.I
)

# Falas/UI escolhidas a dedo para o piloto (casos dificeis e exemplos de cada regra)
CURADOS_SRC = [
    # dialogo, tags, nomes, genero
    "We'll find the fifth and final [FFFF00]DEN OF EVIL[/FFFF00] here.",
    "I think she [FFFF00]WAS[/FFFF00] telling the truth!",
    "I'll [FFFF00]ALWAYS[/FFFF00] be your friend.",
    "[FFFF00]ME[/FFFF00] join [FFFF00]YOU[/FFFF00]? Ha!",
    "Why [FFFF00]DID[/FFFF00] you have that Tinkerbat in your workshop?",
    "You got the [FFFF00]MUD BOG ISLAND MAP[/FFFF00]!",
    "You really [FFFF00]ARE[/FFFF00] a hero Bolo!",
    "You got a [FFFF00]HEART HOLDER[/FFFF00]!",
    "Ready to forge some [FFFF00]HEART HOLDERS[/FFFF00]?",
    "But...",
    "She could be anybody.",
    "I am a [FFFF00]HEXER[/FFFF00]...",
    "Scuttle Town [FFFF00]SQUIDSMITH[/FFFF00] at your serrr-vice!",
    "It's [FFFF00]BRAN-SON[/FFFF00]!!!",
    "... and with those words I became... [FFFF00]BRAN-SON[/FFFF00]!",
    "Guardian Genie! You must [FFFF00]CEASE[/FFFF00] your attack by order of the [FFFF00]SEQUIN LAND SULTANA[/FFFF00]!",
    "You'll take that device to the [FFFF00]AMMO BARON[/FFFF00] in [FFFF00]SCUTTLE TOWN[/FFFF00], right?",
    "You're stalling again, [FFFF00]TECHNO BARON[/FFFF00]!",
    "I still need my new [FFFF00]RECRUITS[/FFFF00]... and that good for nothing Barracuda Joe!",
    "Who's the Pirate Master?",
    "#vo_n_squidbaron_happy#Squid Baron? I haven't seen you in a while. What's the matter?",
    "I'll prepare [FFFF00]DAGRON[/FFFF00] for some live entertainment.",
    "#vo_s_gasp_scared_01#It's a [FFFF00]GIGA LUMMOX[/FFFF00]!",
    "A [FFFF00]CACKLEBAT[/FFFF00]!",
    "Wrench said you were in danger.",
    "#vo_n_tinkerbats_surprised#Tinkerbats, here?",
    "But I think I'm ready to give it a try!",
    "#vo_s_exert_mm_02#I'm ready for anything!",
    "And I'm sorry for running off with Risky and not telling you.",
    "Get off me! I'm fine!",
    "I was a hero, just like you!",
    "Life was so much better when Mayor Scuttlebutt was in charge.",
    "Huzzah! It's Scuttle Town's [FFFF00]GUARDIAN GENIE[/FFFF00], here to save the day!",
    "Those Guardian Genies sure did a number on him!",
    "VOICE: Hungry... Hungry...",
    "I just know she was swallowed by the desert.",
    "Grandpa has such long eye stalks.",
    "Caution: Giga Lummox may become aroused by travelers smelling of [FFFF00]HAM[/FFFF00].",
    "You got the [FFFF00]TRAVEL BROCHURE[/FFFF00]!",
    # UI, itens, mapas, bosses
    "SOLD OUT",
    "Super Monster Milk",
    "Checking for save data. Do not turn the power off.",
    "Are you sure you want to delete the Save Data in this slot?",
    "Pirate Mode Unlocked!",
    "Select a Difficulty!",
    "Heart Squids Collected:",
    "OPTIONS",
    "Exit Game",
    "Empress Spider",
    "Oubliette of Suffering",
    "Pirate Master's Palace",
    "Ye Royal Sewers",
    "Shows the location of Tan Line Island! Show it to Risky!",
    "Shows the location of Mud Bog Island! Show it to Risky!",
    "Shows the location of Frostbite Island! Show it to Risky!",
    "Shows the location of Spiderweb Island! Show it to Risky Boots!",
    "Risky's Boots! Run to build up speed, then press the Y Button when they release their raw energy!",
    "Hold the ZR Button while airborne to deploy Risky's Hat. Use it to float over hazards.",
    "A Heart Squid Totem. Collect for to make a Heart Holder!",
]


def _find_id(units, src, used):
    # primeiro tenta igualdade exata; depois prefixo
    cands = [u for u in units if u["ingles"] == src and u["id"] not in used]
    if not cands:
        cands = [u for u in units if src[:70].lower() in u["ingles"].lower() and u["id"] not in used]
    return cands[0] if cands else None


def selecionar_piloto(units):
    rnd = random.Random(20261222)
    used = set()
    picked = OrderedDict()

    def add(u, cat):
        if u is None or u["id"] in used:
            return False
        used.add(u["id"])
        d = dict(u)
        d["piloto_categoria"] = cat
        picked[u["id"]] = d
        return True

    missing = []
    for src in CURADOS_SRC:
        u = _find_id(units, src, used)
        if u is None:
            missing.append(src)
        else:
            cat = "ui_item" if u["arquivo"] != "Conversations.text" else ("tag" if "[FFFF00]" in u["ingles"] else "curado")
            add(u, "curado_" + cat)

    ativos = [u for u in units if not u.get("fora_escopo")]
    conv = [u for u in ativos if u["arquivo"] == "Conversations.text" and re.search(r"[A-Za-z]", u["ingles"])]
    naoconv = [u for u in ativos if u["arquivo"] != "Conversations.text" and re.search(r"[A-Za-z]", u["ingles"])]

    # UI extras por arquivo
    ui_quota = {
        "Desktop.text": 4, "ShantaeCurse.text": 6, "BossInfo.text": 7,
        "InventoryDescriptions.text": 9, "pc.text": 2, "SaveInfo.text": 7, "ShopText.text": 5,
    }
    for fn, quota in ui_quota.items():
        pool = [u for u in naoconv if u["arquivo"] == fn]
        rnd.shuffle(pool)
        n = 0
        for u in pool:
            if n >= quota:
                break
            if add(u, "ui_extra"):
                n += 1

    # tags extras (dialogo)
    pool = [u for u in conv if "[FFFF00]" in u["ingles"] and "[FFFF00]" in u["ingles"]]
    rnd.shuffle(pool)
    n = 0
    for u in pool:
        if n >= 10:
            break
        if add(u, "tag_extra"):
            n += 1

    # femininas em primeira pessoa
    pool = [u for u in conv if u["genero"] == "f" and u["personagem"] and "[FFFF00]" not in u["ingles"] and FP_RE.search(u["ingles"])]
    rnd.shuffle(pool)
    n = 0
    for u in pool:
        if n >= 12:
            break
        if add(u, "fem_primeira_pessoa"):
            n += 1

    # masculinas em primeira pessoa
    pool = [u for u in conv if u["genero"] == "m" and u["personagem"] and "[FFFF00]" not in u["ingles"] and FP_RE.search(u["ingles"])]
    rnd.shuffle(pool)
    n = 0
    for u in pool:
        if n >= 6:
            break
        if add(u, "masc_primeira_pessoa"):
            n += 1

    # falante desconhecido com primeira pessoa
    pool = [u for u in conv if not u["personagem"] and not u["genero"] and "[FFFF00]" not in u["ingles"] and re.search(r"\bI\b|\bI'm\b|\bI'll\b|\bmy\b", u["ingles"], re.I)]
    rnd.shuffle(pool)
    n = 0
    for u in pool:
        if n >= 6:
            break
        if add(u, "sem_falante_primeira_pessoa"):
            n += 1

    # prefixo de voz extra
    pool = [u for u in conv if u["prefixo_voz"] and "[FFFF00]" not in u["ingles"]]
    rnd.shuffle(pool)
    n = 0
    for u in pool:
        if n >= 5:
            break
        if add(u, "voz_extra"):
            n += 1

    # dialogo geral aleatorio
    pool = [u for u in conv if "[FFFF00]" not in u["ingles"]]
    rnd.shuffle(pool)
    n = 0
    for u in pool:
        if n >= 8:
            break
        if add(u, "dialogo_geral"):
            n += 1

    return list(picked.values()), missing


def main():
    ensure_dirs()
    meta = validar_original()
    print("Original validado:", meta["sha256"][:16] + "...", meta["tamanho"], "bytes")
    units, meta = montar_unidades(verbose=True)
    for u in units:
        u["fora_escopo"] = False
        u["motivo_fora_escopo"] = ""
        if u["arquivo"] == "ShantaeCurse.text" and u["indice"] in CREDITOS_SHANTAE:
            u["fora_escopo"] = True
            u["motivo_fora_escopo"] = "creditos"
        if u["arquivo"] == "Desktop.text" and u["indice"] == 0:
            u["fora_escopo"] = True
            u["motivo_fora_escopo"] = "titulo_original"
    salvar_jsonl(UNIDADES_PATH, units)

    piloto, missing = selecionar_piloto(units)
    salvar_jsonl(PILOTO_PATH, piloto)

    ativos = [u for u in units if not u.get("fora_escopo")]
    conv = [u for u in ativos if u["arquivo"] == "Conversations.text"]
    resumo = {
        "original": meta,
        "unidades": len(units),
        "unidades_em_escopo": len(ativos),
        "fora_escopo": len(units) - len(ativos),
        "por_arquivo": dict(Counter(u["arquivo"] for u in units)),
        "conversas": len(conv),
        "com_falante": sum(bool(u["personagem"]) for u in conv),
        "sem_falante": sum(not u["personagem"] for u in conv),
        "por_genero": dict(Counter(u["genero"] or "?" for u in conv)),
        "linhas_com_tag": sum("[FFFF00]" in u["ingles"] for u in units),
        "linhas_com_prefixo_voz": sum(bool(u["prefixo_voz"]) for u in units),
        "falantes": dict(Counter(u["personagem"] for u in conv if u["personagem"]).most_common()),
        "piloto": {
            "total": len(piloto),
            "por_categoria": dict(Counter(u["piloto_categoria"] for u in piloto)),
            "por_arquivo": dict(Counter(u["arquivo"] for u in piloto)),
            "faltando_curados": missing,
        },
    }
    (REPORTS_DIR / "unidades_resumo.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\nUnidades:", len(units), "| em escopo:", len(ativos), "| fora do escopo:", len(units) - len(ativos))
    print("Conversas:", len(conv), "| com falante:", resumo["com_falante"], "| sem falante:", resumo["sem_falante"], "| genero:", resumo["por_genero"])
    print("Tags:", resumo["linhas_com_tag"], "| prefixo de voz:", resumo["linhas_com_prefixo_voz"])
    print("Piloto:", len(piloto), "linhas |", resumo["piloto"]["por_categoria"])
    if missing:
        print("Curados nao encontrados:", len(missing))
        for m in missing:
            print("  -", m[:100])
    print("Arquivos:", UNIDADES_PATH.name, "e", PILOTO_PATH.name)


if __name__ == "__main__":
    main()
