"""Reconstroi um .vol descompactado (magic 0xb53d32cb) e testa round-trip no Boot.vol.

Layout observado (Boot.vol):
  0x00 u32 magic 0xb53d32cb
  0x04 u32 flags/versao
  0x08 u32 offset da tabela de grupos (u16 cumulativos, terminada em 0)
  0x0c u32 numero de entradas
  0x10 u32 offset da tabela de entradas (cada uma 5 x u32: hash, name_off, data_off, zero, size)
  0x14 u32 names_end (fim da area de nomes; dados comecam no proximo multiplo de 32)
  0x18 u32 campo de tamanho (fica a poucos bytes do fim; no Boot = tamanho - 8)
  tabela de entradas -> nomes NUL-terminados -> padding zeros ate alinhar 32 -> dados
  cada entrada tem data_off alinhado a 32; padding entre arquivos e zeros
"""
import struct
import zlib
from pathlib import Path

MAGIC = 0xB53D32CB
ALIGN = 32


def parse_vol(raw: bytes):
    magic, f04, groups_off, n, table_off, names_end, field18 = struct.unpack_from("<7I", raw, 0)
    assert magic == MAGIC, "magic .vol invalido"
    entries = []
    for i in range(n):
        h, name_off, data_off, zero, size = struct.unpack_from("<5I", raw, table_off + 20 * i)
        name = raw[name_off:raw.index(b"\x00", name_off)].decode("ascii")
        entries.append({"name": name, "hash": h, "name_off": name_off, "data_off": data_off, "zero": zero, "size": size})
    header = {"f04": f04, "groups_off": groups_off, "n": n, "table_off": table_off,
              "names_end": names_end, "field18": field18}
    return header, entries


def align_up(x, a=ALIGN):
    return (x + a - 1) // a * a


def read_entry(raw, e):
    return raw[e["data_off"]:e["data_off"] + e["size"]]


def build_vol(raw: bytes, replacements=None):
    """rebuild com tamanhos iguais ou alterados.

    replacements: dict {nome_arquivo: bytes_novos}. Mantem ordem, hashes, nomes e grupos.
    """
    header, entries = parse_vol(raw)
    replacements = replacements or {}
    out = bytearray(raw[:header["table_off"]])
    # tabela de entradas sera reescrita
    out += b"\x00" * (20 * header["n"])
    # area de nomes: copia tal como original (do fim da tabela ate names_end) e reusa name_offs
    name_area = raw[header["table_off"] + 20 * header["n"]:header["names_end"]]
    out += name_area
    # padding ate o primeiro data_off (align 32) - preserva bytes originais de padding
    data_start = align_up(len(out))
    out += raw[len(out):data_start] if data_start <= len(raw) else b"\x00" * (data_start - len(out))
    # dados
    new_entries = []
    cur = data_start
    for e in entries:
        payload = replacements.get(e["name"], read_entry(raw, e))
        target = align_up(cur)
        if target > cur:
            # padding zeros (como no original)
            out += b"\x00" * (target - cur)
            cur = target
        data_off = len(out)
        out += payload
        cur = len(out)
        ne = dict(e)
        ne["data_off"] = data_off
        ne["size"] = len(payload)
        new_entries.append(ne)
    # alinha tamanho final a 32? No original o ultimo arquivo termina no fim do arquivo
    new_len = len(out)
    # reescreve tabela
    for i, e in enumerate(new_entries):
        struct.pack_into("<5I", out, header["table_off"] + 20 * i, e["hash"], e["name_off"], e["data_off"], e["zero"], e["size"])
    # campo 0x18: desloca junto com o tamanho (mantem o mesmo offset relativo ao fim)
    new_field18 = header["field18"] + (new_len - len(raw))
    struct.pack_into("<I", out, 0x18, new_field18)
    return bytes(out)


def roundtrip(path):
    raw = Path(path).read_bytes()
    out = build_vol(raw)
    if out == raw:
        print("round-trip Boot.vol: IDENTICO (%d bytes)" % len(raw))
    else:
        n = min(len(out), len(raw))
        d = next((i for i in range(n) if out[i] != raw[i]), n)
        print("round-trip DIFERENTE: len %d -> %d, primeira diff 0x%x" % (len(raw), len(out), d))
    header, entries = parse_vol(raw)
    # confere alinhamento dos data_off e hash/nome
    bad = [e["name"] for e in entries if e["data_off"] % 32]
    print("entradas=%d data_off desalinhados=%d ultimo_fim=%d len=%d field18=%d (len-field=%d)" % (
        len(entries), len(bad), entries[-1]["data_off"] + entries[-1]["size"], len(raw), header["field18"], len(raw) - header["field18"]))


if __name__ == "__main__":
    import sys
    p = sys.argv[1] if len(sys.argv) > 1 else r"C:\Users\Marcos\AppData\Local\Temp\opencode\vols\Boot.vol"
    roundtrip(p)
