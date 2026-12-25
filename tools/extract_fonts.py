"""Extrai todos os arquivos .font do Boot.vol de um ShantaeCurse.data.

Uso:
  python tools/extract_fonts.py "original files/ShantaeCurse.data" --out local_assets/fonts_orig
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pipeline.databuild import load_index, inflate_raw
from pipeline.volbuild import parse_vol, read_entry


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("data", help="ShantaeCurse.data de origem")
    ap.add_argument("--out", required=True, help="pasta de saida")
    args = ap.parse_args()

    raw = Path(args.data).read_bytes()
    names, _A, C, _D, E = load_index(raw)
    bi = names.index("Boot.vol")
    boot = inflate_raw(raw[E[bi]:E[bi] + C[bi]])
    _hdr, entries = parse_vol(boot)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    n = 0
    for e in entries:
        if e["name"].lower().endswith(".font"):
            (out / e["name"]).write_bytes(read_entry(boot, e))
            n += 1
    print("Extraidos %d .font para %s" % (n, out))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
