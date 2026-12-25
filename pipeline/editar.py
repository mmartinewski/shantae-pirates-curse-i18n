"""Fluxo amigavel para edicoes manuais na traducao.

Uso:
  python -m pipeline.editar exportar            # cria editar_traducao.csv (nao sobrescreve sem --forcar)
  python -m pipeline.editar exportar --forcar   # recria o CSV a partir da traducao final atual
  python -m pipeline.editar aplicar             # valida o CSV, aplica mudancas e regenera patch + raiz

No CSV, edite somente a coluna traducao. Nao altere id, ingles nem as tags [FFFF00]...[/FFFF00].
"""
from __future__ import annotations

import argparse
import csv
import json
import shutil
import subprocess
import sys
from pathlib import Path

from .config import ROOT, DATA_DIR, SAIDAS_DIR, OVERRIDES_PATH, MODELO_PADRAO, CSV_PATH, DIST_DIR, DATA_FILE, ensure_dirs
from .dados import carregar_jsonl
from .validacao import validate

FINAL_PATH = DATA_DIR / "traducao_final.jsonl"
COLS = ["id", "arquivo", "indice", "personagem", "genero", "ingles", "traducao", "avisos"]


def exportar(forcar: bool = False):
    ensure_dirs()
    if CSV_PATH.exists() and not forcar:
        raise SystemExit("O arquivo %s ja existe. Edite-o e rode 'aplicar', ou use 'exportar --forcar' para recriar a partir da traducao atual." % CSV_PATH)
    finais = carregar_jsonl(FINAL_PATH)
    with open(CSV_PATH, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";", quoting=csv.QUOTE_ALL)
        w.writerow(COLS)
        for r in finais:
            w.writerow([r["id"], r["arquivo"], r["indice"], r["personagem"], r["genero"],
                        r["ingles"], r["pt"], "; ".join(r.get("avisos", []))])
    print("Gerado:", CSV_PATH, "| linhas:", len(finais))
    print("Edite somente a coluna traducao e depois rode: python -m pipeline.editar aplicar")


def _rodar(modulo_args):
    cmd = [sys.executable, "-m"] + modulo_args
    print(">>", " ".join(cmd), flush=True)
    r = subprocess.run(cmd, cwd=str(ROOT))
    if r.returncode != 0:
        raise SystemExit("Falhou: %s" % " ".join(cmd))


def aplicar():
    ensure_dirs()
    if not CSV_PATH.exists():
        raise SystemExit("CSV nao encontrado. Rode primeiro: python -m pipeline.editar exportar")
    finais = {r["id"]: r for r in carregar_jsonl(FINAL_PATH)}
    raw = json.loads(OVERRIDES_PATH.read_text(encoding="utf-8"))
    overrides = dict(raw.get("overrides", {}))

    alterados = 0
    erros = []
    avisos_novos = []
    desconhecidos = 0
    with open(CSV_PATH, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, delimiter=";")
        if reader.fieldnames is None or "id" not in reader.fieldnames or "traducao" not in reader.fieldnames:
            raise SystemExit("CSV invalido: colunas id e traducao sao obrigatorias.")
        for n, row in enumerate(reader, 2):
            rid = (row.get("id") or "").strip()
            if not rid:
                continue
            cur = finais.get(rid)
            if cur is None:
                desconhecidos += 1
                continue
            novo = (row.get("traducao") or "").strip()
            if novo == cur["pt"]:
                continue
            if not novo:
                erros.append((n, rid, "traducao vazia"))
                continue
            # usa o ingles do arquivo final como fonte de verdade (nao confia na coluna ingles editavel)
            val = validate(cur["ingles"], novo, cur.get("personagem", ""), cur.get("genero", ""))
            if val["erros"]:
                erros.append((n, rid, "; ".join(val["erros"])))
                continue
            overrides[rid] = novo
            alterados += 1
            if val["avisos"]:
                avisos_novos.append((rid, "; ".join(val["avisos"])))

    if alterados == 0:
        print("Nenhuma alteracao valida encontrada no CSV.")
        if erros:
            print("Linhas com erro (nao aplicadas):", len(erros))
            for n, rid, msg in erros[:20]:
                print("  linha %d | %s | %s" % (n, rid, msg))
        if desconhecidos:
            print("Linhas com id desconhecido (ignoradas):", desconhecidos)
        return

    raw["overrides"] = overrides
    OVERRIDES_PATH.write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Alteracoes validas:", alterados, "| salvas em", OVERRIDES_PATH)
    if erros:
        print("Linhas com erro (nao aplicadas):", len(erros))
        for n, rid, msg in erros[:20]:
            print("  linha %d | %s | %s" % (n, rid, msg))
        if len(erros) > 20:
            print("  ... e mais", len(erros) - 20)
    if avisos_novos:
        print("Avisos nos textos editados:")
        for rid, msg in avisos_novos[:15]:
            print("  ", rid, "|", msg)
    if desconhecidos:
        print("Linhas com id desconhecido (ignoradas):", desconhecidos)

    # 1) reaplica overrides (nao chama o modelo para linhas sem override novo)
    _rodar(["pipeline.traduzir_completo", "--modelo", MODELO_PADRAO])
    # 2) regenera traducao_final.jsonl + QA + revisao
    _rodar(["pipeline.exportar_revisao"])
    # 3) regenera dist/ e valida o aplicador
    _rodar(["pipeline.gerar_patch"])
    # 4) mantem a copia de teste da raiz sincronizada com dist/
    dist_data = DIST_DIR / DATA_FILE
    root_data = ROOT / "ShantaeCurse.data"
    if dist_data.exists():
        shutil.copyfile(dist_data, root_data)
        print("Copia de teste atualizada:", root_data)
    print("Pronto. Edicoes aplicadas e patch regenerado.")
    if erros:
        print("Atencao: %d linha(s) do CSV tinham erro e NAO foram aplicadas; corrija-as e rode 'aplicar' de novo." % len(erros))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_exp = sub.add_parser("exportar")
    p_exp.add_argument("--forcar", action="store_true")
    sub.add_parser("aplicar")
    args = ap.parse_args()
    if args.cmd == "exportar":
        exportar(forcar=args.forcar)
    elif args.cmd == "aplicar":
        aplicar()


if __name__ == "__main__":
    main()
