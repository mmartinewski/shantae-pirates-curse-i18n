"""Aplicador standalone de patch de traducao de Shantae and the Pirate's Curse.

Uso:
  python aplicar_patch.py ShantaeCurse.data [patch.json] [--out ShantaeCurse.translated.data]
  python aplicar_patch.py ShantaeCurse.data --in-place    (cria backup .original.bak)

So usa biblioteca padrao do Python 3.10+. Nao modifica o arquivo original
(unless --in-place). O patch troca strings e, opcionalmente, arquivos de fonte
dentro de Boot.vol e reconstroi os indices do ShantaeCurse.data; os outros
572 .vol ficam intactos.
"""
import argparse
import base64
import hashlib
import json
import struct
import sys
import zlib
from pathlib import Path

# ---------- constantes do formato ----------
VOL_MAGIC = 0xB53D32CB
TEXT_MAGIC = 0xB9247E83
DATA_N = 573
DATA_OFF_C = 16976
DATA_OFF_D = 21560
DATA_OFF_E = 26144
DATA_START = 30728
ENGLISH_HASH = 0xD4BB6204


def inflate_raw(blob: bytes) -> bytes:
    return zlib.decompressobj(-15).decompress(blob)


def deflate_raw(payload: bytes, level=9) -> bytes:
    co = zlib.compressobj(level, zlib.DEFLATED, -15)
    return co.compress(payload) + co.flush()


def align_up(x, a=32):
    return (x + a - 1) // a * a


# ---------- .text ----------
class TextBuilder:
    def __init__(self, raw: bytes):
        self.raw = raw
        (magic, zero, w8, hash_off, meta_off, count, records_off, groups_off) = struct.unpack_from("<8I", raw, 0)
        if magic != TEXT_MAGIC:
            raise ValueError("magic .text invalido: %08x" % magic)
        self.zero, self.w8 = zero, w8
        self.nlang = (w8 >> 16) & 0xFFFF
        self.hash_off, self.meta_off = hash_off, meta_off
        self.count, self.records_off, self.groups_off = count, records_off, groups_off
        self.meta_block = raw[self.meta_off:self.hash_off]
        self.lang_hashes = list(struct.unpack_from("<%dI" % self.nlang, raw, self.hash_off))
        self.gap_block = raw[self.hash_off + 4 * self.nlang:self.groups_off]
        self.groups = list(struct.unpack_from("<%dI" % ((self.records_off - self.groups_off) // 4), raw, self.groups_off))
        self.keys = []
        self.strs = []
        p = self.records_off
        for _ in range(count):
            self.keys.append(struct.unpack_from("<I", raw, p)[0])
            self.strs.append(list(struct.unpack_from("<%dI" % self.nlang, raw, p + 4)))
            p += 4 + 4 * self.nlang
        self.pool_start = p

    def _read(self, off):
        e = self.raw.find(b"\x00", off)
        return self.raw[off:e]

    def build(self, replacements=None):
        """replacements: dict {(record_idx, col_idx): bytes_sem_nul}."""
        replacements = replacements or {}
        old_to_new = {}
        new_pool = bytearray()
        # ordem original do pool = ordem crescente dos offsets usados
        used = sorted({o for row in self.strs for o in row})
        old_strings = {}
        for old in used:
            old_strings[old] = self._read(old)
            old_to_new[old] = len(new_pool)
            new_pool += old_strings[old] + b"\x00"
        # dedup das strings novas com as antigas e entre si
        new_by_pos = {}
        new_seen = {}
        for (ri, ci), val in replacements.items():
            val = bytes(val)
            found = None
            for old, s in old_strings.items():
                if s == val:
                    found = old_to_new[old]
                    break
            if found is None and val in new_seen:
                found = new_seen[val]
            if found is None:
                found = len(new_pool)
                new_pool += val + b"\x00"
                new_seen[val] = found
            new_by_pos[(ri, ci)] = found
        offsets = []
        for ri in range(self.count):
            row = []
            for ci in range(self.nlang):
                row.append(new_by_pos[(ri, ci)] if (ri, ci) in new_by_pos else old_to_new[self.strs[ri][ci]])
            offsets.append(row)
        # layout
        hash_off = self.meta_off + len(self.meta_block)
        groups_off = hash_off + 4 * self.nlang + len(self.gap_block)
        records_off = groups_off + 4 * len(self.groups)
        pool_start = records_off + self.count * (4 + 4 * self.nlang)
        delta = pool_start
        out = bytearray()
        out += struct.pack("<8I", TEXT_MAGIC, self.zero, self.w8, hash_off, self.meta_off,
                           self.count, records_off, groups_off)
        out += b"\x00" * (self.meta_off - len(out))
        out += self.meta_block
        out += struct.pack("<%dI" % self.nlang, *self.lang_hashes)
        out += self.gap_block
        out += struct.pack("<%dI" % len(self.groups), *self.groups)
        for ri in range(self.count):
            out += struct.pack("<I", self.keys[ri])
            out += struct.pack("<%dI" % self.nlang, *[o + delta for o in offsets[ri]])
        out += new_pool
        return bytes(out)


# ---------- .vol ----------
def parse_vol(raw: bytes):
    magic, f04, groups_off, n, table_off, names_end, field18 = struct.unpack_from("<7I", raw, 0)
    if magic != VOL_MAGIC:
        raise ValueError("magic .vol invalido")
    entries = []
    for i in range(n):
        h, name_off, data_off, zero, size = struct.unpack_from("<5I", raw, table_off + 20 * i)
        end = raw.index(b"\x00", name_off)
        entries.append({"name": raw[name_off:end].decode("ascii"), "hash": h, "name_off": name_off,
                        "data_off": data_off, "zero": zero, "size": size})
    return {"f04": f04, "groups_off": groups_off, "n": n, "table_off": table_off,
            "names_end": names_end, "field18": field18}, entries


def build_vol(raw: bytes, replacements: dict) -> bytes:
    header, entries = parse_vol(raw)
    out = bytearray(raw[:header["table_off"]])
    out += b"\x00" * (20 * header["n"])
    out += raw[header["table_off"] + 20 * header["n"]:header["names_end"]]
    data_start = align_up(len(out))
    if data_start <= len(raw):
        out += raw[len(out):data_start]
    else:
        out += b"\x00" * (data_start - len(out))
    new_entries = []
    cur = data_start
    for e in entries:
        payload = replacements.get(e["name"], raw[e["data_off"]:e["data_off"] + e["size"]])
        target = align_up(cur)
        if target > cur:
            out += b"\x00" * (target - cur)
        new_entries.append(dict(e, data_off=len(out), size=len(payload)))
        out += payload
        cur = len(out)
    new_len = len(out)
    for i, e in enumerate(new_entries):
        struct.pack_into("<5I", out, header["table_off"] + 20 * i, e["hash"], e["name_off"], e["data_off"], e["zero"], e["size"])
    struct.pack_into("<I", out, 0x18, header["field18"] + (new_len - len(raw)))
    return bytes(out)


# ---------- .data ----------
def load_index(data: bytes):
    pos = 2856
    names = []
    for _ in range(DATA_N):
        end = data.index(b"\x00", pos)
        names.append(data[pos:end].decode("ascii"))
        pos = end + 1
    C = list(struct.unpack_from("<%dQ" % DATA_N, data, DATA_OFF_C))
    D = list(struct.unpack_from("<%dQ" % DATA_N, data, DATA_OFF_D))
    E = list(struct.unpack_from("<%dQ" % DATA_N, data, DATA_OFF_E))
    return names, C, D, E


def build_data(raw: bytes, vol_replacements: dict, level=9) -> bytes:
    names, C, D, E = load_index(raw)
    order = sorted(range(DATA_N), key=lambda i: E[i])
    cur = DATA_START
    for i in order:
        if E[i] != cur:
            raise ValueError("layout inesperado do .data em %s" % names[i])
        cur += C[i]
    if cur != len(raw):
        raise ValueError("tamanho do .data nao bate com as tabelas")
    blobs = {}
    for i in range(DATA_N):
        nm = names[i]
        if nm in vol_replacements:
            new_raw = vol_replacements[nm]
            nb = deflate_raw(new_raw, level)
            if inflate_raw(nb) != new_raw:
                raise ValueError("recompressao falhou para " + nm)
            blobs[i] = nb
            C[i] = len(nb)
            D[i] = len(new_raw)
        else:
            blobs[i] = raw[E[i]:E[i] + C[i]]
    new_E = [0] * DATA_N
    cur = DATA_START
    for i in order:
        new_E[i] = cur
        cur += C[i]
    out = bytearray(raw[:DATA_START])
    struct.pack_into("<%dQ" % DATA_N, out, DATA_OFF_C, *C)
    struct.pack_into("<%dQ" % DATA_N, out, DATA_OFF_D, *D)
    struct.pack_into("<%dQ" % DATA_N, out, DATA_OFF_E, *new_E)
    for i in order:
        out += blobs[i]
    return bytes(out)


def apply_patch(raw: bytes, payload: dict) -> bytes:
    orig = payload.get("arquivo_original", {})
    if orig.get("tamanho") and len(raw) != orig["tamanho"]:
        raise SystemExit("arquivo original com tamanho diferente (%d != %d)" % (len(raw), orig["tamanho"]))
    if orig.get("sha256") and hashlib.sha256(raw).hexdigest() != orig["sha256"]:
        raise SystemExit("SHA-256 do arquivo original nao confere; patch abortado")
    names, C, D, E = load_index(raw)
    bi = names.index("Boot.vol")
    boot = inflate_raw(raw[E[bi]:E[bi] + C[bi]])
    _h, entries = parse_vol(boot)
    ent = {e["name"]: e for e in entries}
    new_texts = {}
    for fname, items in payload["traducoes"].items():
        e = ent.get(fname)
        if not e:
            raise SystemExit("arquivo nao existe no Boot.vol: " + fname)
        raw_text = boot[e["data_off"]:e["data_off"] + e["size"]]
        tb = TextBuilder(raw_text)
        col_en = tb.lang_hashes.index(ENGLISH_HASH)
        reps = {}
        for idx_s, item in items.items():
            idx = int(idx_s)
            if idx >= tb.count or ("%08x" % tb.keys[idx]) != item["chave"]:
                raise SystemExit("registro/chave nao confere em %s[%s]" % (fname, idx_s))
            reps[(idx, col_en)] = item["pt"].encode("utf-8")
        new_texts[fname] = tb.build(reps)
    # arquivos binarios opcionais (fontes .font com os glifos Ã/ã/Õ/õ)
    binarios = {}
    for fname, item in payload.get("arquivos_binarios", {}).items():
        if fname not in ent:
            raise SystemExit("arquivo binario nao existe no Boot.vol: " + fname)
        try:
            raw_bin = zlib.decompress(base64.b64decode(item["zlib_b64"]))
        except Exception as exc:
            raise SystemExit("payload binario invalido para %s: %s" % (fname, exc))
        if len(raw_bin) != item.get("tamanho"):
            raise SystemExit("tamanho do arquivo binario nao confere: " + fname)
        if hashlib.sha256(raw_bin).hexdigest() != item.get("sha256"):
            raise SystemExit("SHA-256 do arquivo binario nao confere: " + fname)
        binarios[fname] = raw_bin
        new_texts[fname] = raw_bin
    boot2 = build_vol(boot, new_texts)
    data2 = build_data(raw, {"Boot.vol": boot2})
    # verificacao final
    names2, C2, D2, E2 = load_index(data2)
    bi2 = names2.index("Boot.vol")
    boot_chk = inflate_raw(data2[E2[bi2]:E2[bi2] + C2[bi2]])
    if boot_chk != boot2:
        raise SystemExit("verificacao pos-patch falhou")
    _h2, entries2 = parse_vol(boot_chk)
    ent2 = {e["name"]: e for e in entries2}
    for fname, items in payload["traducoes"].items():
        raw_text = boot_chk[ent2[fname]["data_off"]:ent2[fname]["data_off"] + ent2[fname]["size"]]
        tb = TextBuilder(raw_text)
        col_en = tb.lang_hashes.index(ENGLISH_HASH)
        for idx_s, item in items.items():
            off = tb.strs[int(idx_s)][col_en]
            got = raw_text[off:raw_text.find(b"\x00", off)].decode("utf-8")
            if got != item["pt"]:
                raise SystemExit("string final diferente em %s[%s]" % (fname, idx_s))
    for fname, raw_bin in binarios.items():
        e = ent2[fname]
        got_bin = boot_chk[e["data_off"]:e["data_off"] + e["size"]]
        if got_bin != raw_bin:
            raise SystemExit("arquivo binario final diferente: " + fname)
    return data2


def main():
    ap = argparse.ArgumentParser(description="Aplica o patch de traducao em ShantaeCurse.data")
    ap.add_argument("entrada", help="ShantaeCurse.data original")
    ap.add_argument("patch", nargs="?", default=None, help="patch.json (padrao: ao lado do script)")
    ap.add_argument("--out", default=None, help="arquivo de saida")
    ap.add_argument("--in-place", action="store_true", help="sobrescreve a entrada (cria backup .original.bak)")
    args = ap.parse_args()
    here = Path(__file__).resolve().parent
    patch_path = Path(args.patch) if args.patch else here / "patch.json"
    if not patch_path.exists():
        raise SystemExit("patch nao encontrado: " + str(patch_path))
    payload = json.loads(patch_path.read_text(encoding="utf-8"))
    src = Path(args.entrada)
    raw = src.read_bytes()
    print("Aplicando %d arquivos (%d strings)..." % (
        len(payload["traducoes"]), sum(len(v) for v in payload["traducoes"].values())))
    out = apply_patch(raw, payload)
    if args.in_place:
        bak = src.with_suffix(src.suffix + ".original.bak")
        if not bak.exists():
            bak.write_bytes(raw)
        dst = src
    else:
        dst = Path(args.out) if args.out else src.with_name("ShantaeCurse.translated.data")
    dst.write_bytes(out)
    print("OK: %s (%d -> %d bytes)" % (dst, len(raw), len(out)))


if __name__ == "__main__":
    main()
