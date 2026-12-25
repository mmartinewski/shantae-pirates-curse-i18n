"""Parser dos arquivos .text do ShantaeCurse (magic 0xB9247E83).

Layout:
  0x00 u32 magic
  0x04 u32 0
  0x08 u16 ? / u16 nlang (n de idiomas/colunas)
  0x0c u32 offset da tabela de hashes de idioma (nlang x u32)
  0x10 u32 0x20
  0x14 u32 total de registros
  0x18 u32 offset dos registros
  0x1c u32 offset da tabela de grupos (u32 cumulativos, ultimo == total)
  grupos: u32 ate 0x18
  uma lista variavel de u16 entre 0x20 e 0x0c
  hashes de idioma em 0x0c (nlang x u32)
  registros em 0x18: cada um = key_hash u32 + nlang x u32 offset
  pool de strings: UTF-8 terminadas em 0, offsets absolutos no arquivo
"""
import struct
import sys
from pathlib import Path

MAGIC = 0xB9247E83


class TextFile:
    def __init__(self, data: bytes):
        self.data = data
        magic, zero, w8, self.hash_off, self.off_10, self.count, self.records_off, self.groups_off = struct.unpack_from("<8I", data, 0)
        if magic != MAGIC:
            raise ValueError("magic invalido: %08x" % magic)
        self.w8 = w8
        self.nlang = (w8 >> 16) & 0xFFFF
        # hashes de idioma (na ordem das colunas)
        self.lang_hashes = list(struct.unpack_from("<%dI" % self.nlang, data, self.hash_off))
        # grupos: u32 cumulativos de groups_off ate records_off
        ng = (self.records_off - self.groups_off) // 4
        self.groups = list(struct.unpack_from("<%dI" % ng, data, self.groups_off))
        # registros
        self.records = []  # (key_hash, [offsets])
        p = self.records_off
        for _ in range(self.count):
            key = struct.unpack_from("<I", data, p)[0]
            offs = list(struct.unpack_from("<%dI" % self.nlang, data, p + 4))
            self.records.append((key, offs))
            p += 4 + 4 * self.nlang
        self.pool_start = p

    def string_at(self, off):
        if off >= len(self.data):
            return None
        e = self.data.find(b"\x00", off)
        if e < 0:
            e = len(self.data)
        return self.data[off:e].decode("utf-8", "replace")

    def rows(self):
        for key, offs in self.records:
            yield key, [self.string_at(o) for o in offs]


def load(path):
    return TextFile(Path(path).read_bytes())


if __name__ == "__main__":
    import json
    base = Path(r"C:\Users\Marcos\AppData\Local\Temp\opencode\vols")
    for nm in ("Desktop.text", "waterfall.text", "Collectables.text", "ShantaeCurse.text", "Conversations.text"):
        d = (base / nm).read_bytes()
        t = TextFile(d)
        print("=== %s: nlang=%d count=%d groups=%d pool_start=%d file=%d" % (nm, t.nlang, t.count, len(t.groups), t.pool_start, len(d)))
        print("   lang_hashes:", [hex(h) for h in t.lang_hashes])
        print("   groups:", t.groups[:12], "..." if len(t.groups) > 12 else "")
        bad = 0
        for key, offs in t.records:
            for o in offs:
                if o < t.pool_start or o > len(d):
                    bad += 1
        print("   offsets fora do pool:", bad)
        for key, strs in list(t.rows())[:2]:
            print("   key=%08x -> %s" % (key, [s[:45] if s else s for s in strs]))
