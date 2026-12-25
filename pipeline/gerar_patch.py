"""Gera o patch de traducao a partir de locales/<locale>/data/traducao_final.jsonl.

Saidas em dist/<locale>/:
  ShantaeCurse.<locale>.data - arquivo completo traduzido (para teste no jogo)
  patch.json                 - payload enxuto (strings alteradas + fontes)
  aplicar_patch.py           - aplicador standalone (copia do aplicador validado)

O arquivo .data final e produzido pelo proprio aplicador standalone (fonte de verdade
do que o usuario final vai executar) e depois conferido de forma independente.

Uso:
  python -m pipeline.gerar_patch
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import shutil
import struct
import zlib
from pathlib import Path

from .config import (
    ROOT, ORIGINAL_DATA, DATA_DIR, DIST_DIR, FONTS_DIR, LOCALE, DATA_FILE,
    PATCH_FILE, SUMMARY_FILE, LEIA_ME_TEMPLATE, TEXT_FILES, ENGLISH_HASH,
    UNIDADES_PATH,
)
from .dados import carregar_jsonl, validar_original, ORIGINAL_SIZE, ORIGINAL_SHA256

from .textformat import TextFile
from .volbuild import parse_vol, read_entry
from .databuild import load_index, inflate_raw
import aplicar_patch as aplicador_validado


FONT_MAGIC = 0xBAF8A21A


def validar_font(raw_font: bytes) -> int:
    """Confere a estrutura basica de um .font (cabecalho, tabelas e offsets)."""
    if len(raw_font) < 44 or struct.unpack_from("<I", raw_font, 0)[0] != FONT_MAGIC:
        raise SystemExit("arquivo .font com magic invalido")
    cnt = struct.unpack_from("<H", raw_font, 6)[0]
    go = struct.unpack_from("<I", raw_font, 0x14)[0]
    fim_main = struct.unpack_from("<I", raw_font, 0x24)[0]
    t2 = struct.unpack_from("<I", raw_font, 0x28)[0]
    lut_ini = struct.unpack_from("<I", raw_font, 0x0C)[0]
    lut_fim = struct.unpack_from("<I", raw_font, 0x10)[0]
    if cnt <= 0 or go + cnt * 20 > len(raw_font) or t2 + cnt * 12 > len(raw_font):
        raise SystemExit("tabelas .font fora dos limites")
    if fim_main < go + cnt * 20 or t2 < fim_main:
        raise SystemExit("cabecalho .font inconsistente")
    if not (44 <= lut_ini < lut_fim <= go) or (lut_fim - lut_ini) % 2 or lut_fim - lut_ini < 4:
        raise SystemExit("LUT .font fora dos limites")
    lut = list(struct.unpack_from("<%dH" % ((lut_fim - lut_ini) // 2), raw_font, lut_ini))
    if lut[0] != 0 or lut[-1] != cnt or any(lut[i] >= lut[i + 1] for i in range(len(lut) - 1)):
        raise SystemExit("LUT .font inconsistente com a contagem de glifos")
    vistos = set()
    for i in range(cnt):
        cp, _w, _h, _xo, _yo, _f5, off = struct.unpack_from("<IhhhhiI", raw_font, go + 20 * i)
        sw, sh, _sxo, _syo, soff = struct.unpack_from("<hhhhI", raw_font, t2 + 12 * i)
        if cp in vistos:
            raise SystemExit("codepoint duplicado em .font: U+%04X" % cp)
        vistos.add(cp)
        if off and (off >= len(raw_font) or _w < 0 or _h < 0):
            raise SystemExit("offset principal invalido em .font U+%04X" % cp)
        if soff and (soff >= len(raw_font) or sw < 0 or sh < 0):
            raise SystemExit("offset secundario invalido em .font U+%04X" % cp)
    return cnt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--final", default=str(DATA_DIR / "traducao_final.jsonl"))
    ap.add_argument("--dist", default=str(DIST_DIR))
    args = ap.parse_args()

    meta = validar_original(ORIGINAL_DATA)
    registros = carregar_jsonl(Path(args.final))
    dist = Path(args.dist)
    dist.mkdir(parents=True, exist_ok=True)

    unidades = carregar_jsonl(UNIDADES_PATH)
    esperados = [u["id"] for u in unidades if not u.get("fora_escopo")]
    ids_finais = {r["id"] for r in registros}
    faltando = [i for i in esperados if i not in ids_finais]
    if faltando:
        raise SystemExit("Faltam %d unidades em traducao_final.jsonl (ex.: %s)." % (
            len(faltando), ", ".join(faltando[:5])))

    by_file = {}
    unchanged = 0
    problemas = 0
    for r in registros:
        if r.get("erros"):
            problemas += 1
            continue
        if r["arquivo"] not in TEXT_FILES:
            continue
        pt = (r.get("pt") or "").strip()
        if not pt:
            problemas += 1
            continue
        if pt == r["ingles"]:
            unchanged += 1
            continue
        by_file.setdefault(r["arquivo"], []).append(r)
    if problemas:
        raise SystemExit("Existem %d registros com erro/vazio em traducao_final.jsonl; corrija antes do patch." % problemas)

    raw = ORIGINAL_DATA.read_bytes()
    if hashlib.sha256(raw).hexdigest() != ORIGINAL_SHA256 or len(raw) != ORIGINAL_SIZE:
        raise SystemExit("Original mudou de forma inesperada.")
    names, A, C, D, E = load_index(raw)
    bi = names.index("Boot.vol")
    boot = inflate_raw(raw[E[bi]:E[bi] + C[bi]])
    _h, entries = parse_vol(boot)
    ent = {e["name"]: e for e in entries}

    payload = {
        "versao": 1,
        "jogo": "Shantae and the Pirate's Curse",
        "versao_jogo": "1.03",
        "arquivo_original": {"tamanho": len(raw), "sha256": hashlib.sha256(raw).hexdigest()},
        "traducoes": {},
    }
    for fname, changes in by_file.items():
        if fname not in ent:
            raise SystemExit("Arquivo nao encontrado no Boot.vol: " + fname)
        raw_text = read_entry(boot, ent[fname])
        tf = TextFile(raw_text)
        col_en = tf.lang_hashes.index(ENGLISH_HASH)
        file_payload = {}
        seen_idx = set()
        for r in changes:
            idx = int(r["indice"])
            if idx in seen_idx:
                raise SystemExit("Indice duplicado em %s: %d" % (fname, idx))
            seen_idx.add(idx)
            if idx >= tf.count:
                raise SystemExit("Indice fora do intervalo em %s: %d" % (fname, idx))
            rec_key = "%08x" % tf.records[idx][0]
            if rec_key != r["chave"]:
                raise SystemExit("Chave divergente em %s[%d]: final=%s arquivo=%s" % (fname, idx, r["chave"], rec_key))
            got_src = tf.string_at(tf.records[idx][1][col_en])
            if got_src != r["ingles"]:
                raise SystemExit("Texto de origem divergente em %s[%d]" % (fname, idx))
            file_payload[str(idx)] = {"chave": r["chave"], "pt": r["pt"]}
        payload["traducoes"][fname] = file_payload
        print("  %-28s %4d strings | %7d bytes (origem)" % (fname, len(changes), len(raw_text)))

    # Fontes .font com os glifos Ã/ã/Õ/õ (e Ç/Õ nos botoes coloridos).
    payload["arquivos_binarios"] = {}
    raw_binarios = {}
    fontes_dir = FONTS_DIR
    fontes = sorted(fontes_dir.glob("*.font")) if fontes_dir.is_dir() else []
    total_fontes_brutas = 0
    for fp in fontes:
        fname = fp.name
        if fname not in ent:
            raise SystemExit("Fonte nao existe no Boot.vol: " + fname)
        raw_bin = fp.read_bytes()
        cnt = validar_font(raw_bin)
        comp = zlib.compress(raw_bin, 9)
        payload["arquivos_binarios"][fname] = {
            "tamanho": len(raw_bin),
            "sha256": hashlib.sha256(raw_bin).hexdigest(),
            "glifos": cnt,
            "zlib_b64": base64.b64encode(comp).decode("ascii"),
        }
        raw_binarios[fname] = raw_bin
        total_fontes_brutas += len(raw_bin)
    print("  %-28s %4d fontes | %7d bytes (origem) | %7d bytes (zlib)" % (
        "arquivos_binarios", len(fontes), total_fontes_brutas,
        sum(len(v["zlib_b64"]) for v in payload["arquivos_binarios"].values())))

    # Fonte de verdade: o aplicador standalone que sera distribuido.
    data2 = aplicador_validado.apply_patch(raw, payload)

    # ---------- verificacao independente do resultado ----------
    names2, A2, C2, D2, E2 = load_index(data2)
    order = sorted(range(len(names)), key=lambda i: E[i])
    changed_vols = [names2[i] for i in order if raw[E[i]:E[i] + C[i]] != data2[E2[i]:E2[i] + C2[i]]]
    if changed_vols != ["Boot.vol"]:
        raise SystemExit("Volumes alterados inesperados: %s" % changed_vols)
    boot2 = inflate_raw(data2[E2[bi]:E2[bi] + C2[bi]])
    if len(boot2) != D2[bi]:
        raise SystemExit("Tamanho descompactado do Boot.vol novo nao bate com a tabela.")
    _h2, entries2 = parse_vol(boot2)
    ent2 = {e["name"]: e for e in entries2}
    modified = set(payload["traducoes"]) | set(payload["arquivos_binarios"])
    for e in entries:
        nm = e["name"]
        a = boot[e["data_off"]:e["data_off"] + e["size"]]
        b = boot2[ent2[nm]["data_off"]:ent2[nm]["data_off"] + ent2[nm]["size"]]
        if nm in modified:
            continue
        if a != b:
            raise SystemExit("Arquivo nao modificado do Boot.vol mudou: " + nm)
    for fname, items in payload["traducoes"].items():
        raw_text = boot2[ent2[fname]["data_off"]:ent2[fname]["data_off"] + ent2[fname]["size"]]
        tf = TextFile(raw_text)
        col_en = tf.lang_hashes.index(ENGLISH_HASH)
        for idx_s, item in items.items():
            idx = int(idx_s)
            got = tf.string_at(tf.records[idx][1][col_en])
            if got != item["pt"]:
                raise SystemExit("Texto final nao confere em %s[%s]" % (fname, idx_s))
    for fname, raw_bin in raw_binarios.items():
        e2 = ent2[fname]
        got_bin = boot2[e2["data_off"]:e2["data_off"] + e2["size"]]
        if got_bin != raw_bin:
            raise SystemExit("Fonte final nao confere: " + fname)
    # confere que o aplicador e idempotente em relacao ao payload (reaplicar no original da o mesmo resultado)
    if aplicador_validado.apply_patch(raw, payload) != data2:
        raise SystemExit("Aplicador nao e deterministico.")

    out_data = dist / DATA_FILE
    out_data.write_bytes(data2)
    (dist / PATCH_FILE).write_text(json.dumps(payload, ensure_ascii=False, indent=0), encoding="utf-8")
    shutil.copyfile(ROOT / "aplicar_patch.py", dist / "aplicar_patch.py")

    total_str = sum(len(v) for v in payload["traducoes"].values())
    resumo = {
        "locale": LOCALE,
        "arquivo_dados": DATA_FILE,
        "arquivo_patch": PATCH_FILE,
        "original": meta,
        "strings_alteradas": total_str,
        "strings_iguais_ao_original": unchanged,
        "arquivos": {k: len(v) for k, v in payload["traducoes"].items()},
        "arquivos_binarios": {
            "quantidade": len(raw_binarios),
            "nomes": sorted(raw_binarios),
            "bytes_descompactados": sum(len(v) for v in raw_binarios.values()),
        },
        "shantae_data": {
            "tamanho": len(data2),
            "sha256": hashlib.sha256(data2).hexdigest(),
            "delta_bytes": len(data2) - len(raw),
        },
        "boot_vol": {"tamanho_original": len(boot), "tamanho_novo": len(boot2), "delta_bytes": len(boot2) - len(boot)},
        "boot_comprimido": {"original": C[bi], "novo": C2[bi], "delta_bytes": C2[bi] - C[bi]},
        "volumes_alterados": changed_vols,
        "patch_json_bytes": (dist / PATCH_FILE).stat().st_size,
        "verificacoes": {
            "aplicador_standalone_usado_como_fonte": True,
            "strings_finais_conferidas": True,
            "fontes_finais_conferidas": True,
            "arquivos_nao_modificados_do_boot_vol_intactos": True,
            "somente_boot_vol_alterado": True,
        },
    }
    (dist / SUMMARY_FILE).write_text(json.dumps(resumo, ensure_ascii=False, indent=1), encoding="utf-8")
    # mantem o LEIA-ME (template do locale) com tamanho/hash/contagem atualizados
    if LEIA_ME_TEMPLATE.exists():
        txt = LEIA_ME_TEMPLATE.read_text(encoding="utf-8")
        sha = resumo["shantae_data"]["sha256"]
        txt = re.sub(r"arquivo do jogo já traduzido \([\d.]+ bytes\)", "arquivo do jogo já traduzido (%s bytes)" % format(len(data2), ",").replace(",", "."), txt)
        txt = re.sub(r"(SHA-256 do arquivo já traduzido \(%s\):\n)[0-9a-f]{64}" % re.escape(DATA_FILE), r"\g<1>" + sha, txt)
        txt = re.sub(r"- [\d.]+ strings traduzidas em 8 arquivos", "- %s strings traduzidas em 8 arquivos" % format(total_str, ",").replace(",", "."), txt)
        txt = re.sub(r"2\.\d{3}/2\.\d{3} textos em escopo \([\d.]+ alterados",
                     "%s/%s textos em escopo (%s alterados" % (
                         format(len(esperados), ",").replace(",", "."),
                         format(len(esperados), ",").replace(",", "."),
                         format(total_str, ",").replace(",", ".")), txt)
        txt = re.sub(r"Desktop\.text \(\d+\)", "Desktop.text (%d)" % len(payload["traducoes"].get("Desktop.text", {})), txt)
        txt = re.sub(r"todas as [\d.]+ strings finais batem",
                     "todas as %s strings finais batem" % format(total_str, ",").replace(",", "."), txt)
        (dist / "LEIA-ME.txt").write_text(txt, encoding="utf-8")
    print("Strings alteradas:", total_str, "| arquivos:", len(payload["traducoes"]))
    print("Boot.vol:", len(boot), "->", len(boot2), "bytes | comprimido:", C[bi], "->", C2[bi], "(%+d)" % (C2[bi] - C[bi]))
    print(".data:", len(raw), "->", len(data2), "bytes (%+d)" % (len(data2) - len(raw)))
    print("Patch JSON:", resumo["patch_json_bytes"], "bytes | volumes alterados:", changed_vols)
    print("Verificacoes independentes: OK")
    print("Saidas:", out_data, dist / PATCH_FILE, dist / "aplicar_patch.py")


if __name__ == "__main__":
    main()
