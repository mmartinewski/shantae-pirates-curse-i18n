"""Reconstroi ShantaeCurse.data a partir do original, substituindo .vol opcionalmente.

Layout do .data (confirmado):
  0x00..0x2c cabecalho (magic 0x18f32f12, contagem 573, offsets das tabelas e inicio dos dados 30728)
  ... nomes dos 573 .vol (ASCII NUL-terminados, a partir de 2856)
  A: u32[573] em 14104 (ids/hashes; preservar)
  area 16396..16976 (bytes 0/1; preservar)
  C: u64[573] em 16976 (tamanho comprimido)
  D: u64[573] em 21560 (tamanho descompactado)
  E: u64[573] em 26144 (offset do blob no .data)
  dados: blobs raw-deflate (wbits -15) empacotados na ordem de E, sem gaps
"""
import struct
import zlib
from pathlib import Path

N = 573
OFF_A = 14104
OFF_C = 16976
OFF_D = 21560
OFF_E = 26144
DATA_START = 30728


def load_index(data: bytes):
    pos = 2856
    names = []
    for _ in range(N):
        end = data.index(b"\x00", pos)
        names.append(data[pos:end].decode("ascii"))
        pos = end + 1
    A = list(struct.unpack_from("<%dI" % N, data, OFF_A))
    C = list(struct.unpack_from("<%dQ" % N, data, OFF_C))
    D = list(struct.unpack_from("<%dQ" % N, data, OFF_D))
    E = list(struct.unpack_from("<%dQ" % N, data, OFF_E))
    return names, A, C, D, E


def deflate_raw(payload: bytes, level=9) -> bytes:
    co = zlib.compressobj(level, zlib.DEFLATED, -15)
    return co.compress(payload) + co.flush()


def inflate_raw(blob: bytes) -> bytes:
    return zlib.decompressobj(-15).decompress(blob)


def build_data(raw: bytes, vol_replacements=None, level=9) -> bytes:
    """vol_replacements: {nome_vol: bytes_do_vol_descompactado_novo}."""
    vol_replacements = vol_replacements or {}
    names, A, C, D, E = load_index(raw)
    order = sorted(range(N), key=lambda i: E[i])

    # valida que o layout original e continuo (sem gaps/sobreposicoes)
    cur = DATA_START
    for i in order:
        assert E[i] == cur, "gap/overlap em %s: E=%d esperado=%d" % (names[i], E[i], cur)
        cur += C[i]
    assert cur == len(raw)

    new_blobs = {}
    for i in range(N):
        nm = names[i]
        blob_old = raw[E[i]:E[i] + C[i]]
        if nm in vol_replacements:
            new_raw = vol_replacements[nm]
            new_blob = deflate_raw(new_raw, level)
            assert inflate_raw(new_blob) == new_raw
            new_blobs[i] = new_blob
            D[i] = len(new_raw)
            C[i] = len(new_blob)
        else:
            new_blobs[i] = blob_old

    # recalcula offsets na ordem fisica
    new_E = [0] * N
    cur = DATA_START
    for i in order:
        new_E[i] = cur
        cur += C[i]
    new_len = cur

    out = bytearray(raw[:DATA_START])
    # reescreve C, D e E (as demais areas ficam identicas)
    struct.pack_into("<%dQ" % N, out, OFF_C, *C)
    struct.pack_into("<%dQ" % N, out, OFF_D, *D)
    struct.pack_into("<%dQ" % N, out, OFF_E, *new_E)
    for i in order:
        out += new_blobs[i]
    assert len(out) == new_len
    return bytes(out)


if __name__ == "__main__":
    import sys
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(r"C:\ai_lab\workspaces\shantae_curse\ShantaeCurse.data")
    raw = src.read_bytes()
    out = build_data(raw)
    print("round-trip .data (sem alteracoes):", "IDENTICO" if out == raw else "DIFERENTE", "len", len(raw), "->", len(out))
    # teste de recompressao do Boot.vol (sem mudar conteudo)
    names, A, C, D, E = load_index(raw)
    bi = names.index("Boot.vol")
    boot = inflate_raw(raw[E[bi]:E[bi] + C[bi]])
    for lv in (6, 9):
        nb = deflate_raw(boot, lv)
        print("Boot.vol raw=%d comprimido_original=%d comprimido_nivel%d=%d delta=%+d" % (
            len(boot), C[bi], lv, len(nb), len(nb) - C[bi]))
