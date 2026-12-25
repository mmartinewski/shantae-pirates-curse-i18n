"""Traduz todas as unidades em escopo com o modelo local, com checkpoint e retomada.

Uso:
  python -m pipeline.traduzir_completo --modelo translategemma:12b
  python -m pipeline.traduzir_completo --modelo translategemma:12b --arquivo Conversations.text
  python -m pipeline.traduzir_completo --modelo translategemma:12b --limite 50 --saida saidas/teste.jsonl
  python -m pipeline.traduzir_completo --modelo translategemma:12b --refazer
"""
from __future__ import annotations

import argparse
import json
import re
import time
from collections import Counter
from pathlib import Path

from .config import (
    UNIDADES_PATH, SAIDAS_DIR, REPORTS_DIR, MODELO_PADRAO, ensure_dirs, load_glossary, override_para,
)
from .dados import carregar_jsonl, salvar_jsonl
from .mascarar import Protector, VOICE_PREFIX_RE
from .validacao import validate
from .traduzir_piloto import traduzir_unidade
from .ollama_client import OllamaError

LETRA_RE = re.compile(r"[A-Za-z]")


def _resultado_simbolo(u):
    pt = u["ingles"]
    val = validate(pt, pt, u.get("personagem", ""), u.get("genero", ""))
    return {
        "status": "ok" if not val["erros"] else "falha",
        "pt": pt if not val["erros"] else "", "bruto": pt, "mascarado": "",
        "tokens": [], "esperado": [], "tentativas": 0,
        "erros": val["erros"], "avisos": val["avisos"], "ajustes": [],
        "tempo_s": 0.0, "eval_count": 0, "prompt_eval_count": 0, "origem": "simbolo",
        "id": u["id"], "arquivo": u["arquivo"], "indice": u["indice"], "chave": u["chave"],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--modelo", default=MODELO_PADRAO)
    ap.add_argument("--entrada", default=str(UNIDADES_PATH))
    ap.add_argument("--saida", default=str(SAIDAS_DIR / "traducao_completa.jsonl"))
    ap.add_argument("--arquivo", default="", help="traduzir apenas um arquivo .text")
    ap.add_argument("--limite", type=int, default=0)
    ap.add_argument("--refazer", action="store_true")
    ap.add_argument("--max-tentativas", type=int, default=3)
    ap.add_argument("--progresso", type=int, default=50)
    ap.add_argument("--pausa", type=float, default=0.0)
    args = ap.parse_args()

    ensure_dirs()
    saida = Path(args.saida)
    todas = carregar_jsonl(args.entrada)
    unidades = [u for u in todas if not u.get("fora_escopo")]
    if args.arquivo:
        unidades = [u for u in unidades if u["arquivo"] == args.arquivo]
    if args.limite:
        unidades = unidades[:args.limite]

    done = {}
    if saida.exists() and not args.refazer:
        for r in carregar_jsonl(saida):
            done[r["id"]] = r
    elif args.refazer and saida.exists():
        saida.unlink()

    prot = Protector()
    gloss_ver = load_glossary().get("versao", 1)
    t_all = time.time()
    total = len(unidades)
    feitos = sum(1 for u in unidades if u["id"] in done and done[u["id"]].get("status") == "ok")
    falhas = sum(1 for u in unidades if u["id"] in done and done[u["id"]].get("status") != "ok")
    pendentes = sum(1 for u in unidades if u["id"] not in done or done[u["id"]].get("status") != "ok")
    print("Modelo=%s | unidades=%d | ja_ok=%d | falhas_anteriores=%d | pendentes=%d | glossario=v%s" % (
        args.modelo, total, feitos, falhas, pendentes, gloss_ver), flush=True)

    for i, u in enumerate(unidades, 1):
        prev = done.get(u["id"])
        ov = override_para(u["id"])
        # Se o override mudou depois que a linha foi salva, reaplica o override.
        if prev and prev.get("status") == "ok" and (ov is None or prev.get("pt") == ov):
            continue
        body = VOICE_PREFIX_RE.sub("", u["ingles"], count=1)
        if not LETRA_RE.search(body):
            res = _resultado_simbolo(u)
        else:
            try:
                res, _masked = traduzir_unidade(prot, u, args.modelo, args.max_tentativas)
            except OllamaError as exc:
                print("ERRO FATAL no Ollama apos %d/%d: %s" % (i - 1, total, exc), flush=True)
                raise SystemExit(2)
            res.update({"id": u["id"], "arquivo": u["arquivo"], "indice": u["indice"], "chave": u["chave"]})
        res.update({"modelo": args.modelo, "glossario_versao": gloss_ver})
        with open(saida, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(res, ensure_ascii=False) + "\n")
        done[u["id"]] = res
        if res["status"] == "ok":
            feitos += 1
        else:
            falhas += 1
        if i % args.progresso == 0 or i == total or res["status"] != "ok":
            print("[%4d/%4d] ok=%d falha=%d | ultimo=%s %.1fs %d tent. | decorrido=%.0fs" % (
                i, total, feitos, falhas, res["status"], res.get("tempo_s", 0.0),
                res.get("tentativas", 0), time.time() - t_all), flush=True)
        if args.pausa:
            time.sleep(args.pausa)

    finais = [done[u["id"]] for u in unidades if u["id"] in done]
    salvar_jsonl(saida, finais)
    ok = [r for r in finais if r["status"] == "ok"]
    bad = [r for r in finais if r["status"] != "ok"]
    avisos = Counter(a.split(":")[0] for r in ok for a in r.get("avisos", []))
    resumo = {
        "modelo": args.modelo, "glossario_versao": gloss_ver,
        "total": len(finais), "ok": len(ok), "falhas": len(bad),
        "origem": dict(Counter(r.get("origem", "modelo") for r in finais)),
        "tentativas": dict(Counter(r.get("tentativas", 0) for r in finais)),
        "tempo_total_s": round(time.time() - t_all, 1),
        "tempo_medio_ok_s": round(sum(r.get("tempo_s", 0.0) for r in ok) / max(1, len(ok)), 2),
        "avisos": dict(avisos.most_common()),
        "falhas_detalhe": [{"id": r["id"], "erros": r["erros"], "bruto": r["bruto"][:200]} for r in bad],
        "avisos_detalhe": [{"id": r["id"], "avisos": r["avisos"], "pt": r["pt"]} for r in ok if r.get("avisos")],
    }
    (REPORTS_DIR / "traducao_completa_resumo.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=1), encoding="utf-8")
    print("FIM: %d/%d ok | falhas=%d | origem=%s | tentativas=%s | total=%.0fs" % (
        len(ok), len(finais), len(bad), resumo["origem"], resumo["tentativas"], resumo["tempo_total_s"]))
    if avisos:
        print("Avisos:", dict(avisos.most_common()))
    for r in bad[:15]:
        print("  FALHA", r["id"], r["erros"], "|", r["bruto"][:100])
    print("Saida:", saida)


if __name__ == "__main__":
    main()
