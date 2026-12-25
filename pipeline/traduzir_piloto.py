"""Executa o piloto de traducao com o modelo local via Ollama.

Uso:
  python -m pipeline.traduzir_piloto --modelo translategemma:12b
  python -m pipeline.traduzir_piloto --modelo translategemma:12b --limite 20 --saida saidas/teste.jsonl
  python -m pipeline.traduzir_piloto --modelo translategemma:12b --refazer
"""
from __future__ import annotations

import argparse
import json
import time
from collections import Counter
from pathlib import Path

from .config import PILOTO_PATH, SAIDAS_DIR, REPORTS_DIR, MODELO_PADRAO, ensure_dirs, load_glossary, override_para
from .dados import carregar_jsonl, salvar_jsonl
from .mascarar import Protector, restore_output
from .validacao import validate
from .prompt import montar_prompt, PROMPT_VERSAO
from .ollama_client import chat, OllamaError
from .posprocessamento import posprocessar


def traduzir_unidade(prot: Protector, u: dict, modelo: str, max_tentativas: int = 3):
    ov = override_para(u["id"])
    if ov is not None:
        val = validate(u["ingles"], ov, u.get("personagem", ""), u.get("genero", ""))
        status = "ok" if not val["erros"] else "falha"
        return {
            "status": status, "pt": ov if status == "ok" else "", "bruto": ov, "mascarado": "",
            "tokens": [], "esperado": [], "tentativas": 0, "erros": val["erros"], "avisos": val["avisos"],
            "tempo_s": 0.0, "eval_count": 0, "prompt_eval_count": 0, "origem": "override",
        }, None
    masked = prot.protect(u["ingles"])
    erros = []
    bruto = ""
    tentativas = 0
    eval_total = 0
    prompt_tokens = 0
    tempo = 0.0
    for tentativa in range(1, max_tentativas + 1):
        tentativas = tentativa
        prompt = montar_prompt(u, masked, lembrete=(tentativa > 1))
        temp = 0.0 if tentativa == 1 else 0.15
        resp = chat(modelo, prompt, temperature=temp)
        tempo += resp["elapsed"]
        eval_total += resp.get("eval_count", 0) or 0
        prompt_tokens += resp.get("prompt_eval_count", 0) or 0
        bruto = resp["content"]
        restaurado, erros_restore = restore_output(bruto, masked.tokens, masked.expected, masked.bold_pairs)
        erros = list(erros_restore)
        if not erros:
            # UI: se o original nao termina em pontuacao e a saida ganhou um ponto final,
            # remove o ponto (rotulos de menu/item nao devem virar frases).
            if u["arquivo"] != "Conversations.text":
                src_body = masked.body.rstrip()
                if restaurado.endswith(".") and not restaurado.endswith("...") and not src_body.endswith((".", "!", "?", "…", ":")):
                    restaurado = restaurado[:-1].rstrip()
            antes = masked.prefix + restaurado
            final = posprocessar(u["ingles"], antes)
            val = validate(u["ingles"], final, u.get("personagem", ""), u.get("genero", ""))
            erros = list(val["erros"])
            avisos = list(val["avisos"])
            ajustes = ["pontuacao/contracao"] if final != antes else []
            if not erros:
                return {
                    "status": "ok", "pt": final, "bruto": bruto, "mascarado": masked.masked,
                    "tokens": masked.tokens, "esperado": masked.expected, "tentativas": tentativas,
                    "erros": [], "avisos": avisos, "ajustes": ajustes, "tempo_s": round(tempo, 2),
                    "eval_count": eval_total, "prompt_eval_count": prompt_tokens, "origem": "modelo",
                }, masked
        else:
            avisos = []
    return {
        "status": "falha", "pt": "", "bruto": bruto, "mascarado": masked.masked,
        "tokens": masked.tokens, "esperado": masked.expected, "tentativas": tentativas,
        "erros": erros, "avisos": [], "tempo_s": round(tempo, 2),
        "eval_count": eval_total, "prompt_eval_count": prompt_tokens, "origem": "modelo",
    }, masked


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--modelo", default=MODELO_PADRAO)
    ap.add_argument("--entrada", default=str(PILOTO_PATH))
    ap.add_argument("--saida", default=str(SAIDAS_DIR / "piloto_translategemma_12b.jsonl"))
    ap.add_argument("--limite", type=int, default=0)
    ap.add_argument("--refazer", action="store_true")
    ap.add_argument("--max-tentativas", type=int, default=3)
    ap.add_argument("--pausa", type=float, default=0.0, help="pausa opcional entre itens (segundos)")
    args = ap.parse_args()

    ensure_dirs()
    saida = Path(args.saida)
    unidades = carregar_jsonl(args.entrada)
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
    stats = Counter({r["status"]: 1 for r in done.values()})
    n_total = len(unidades)
    feitos_nesta = 0
    for i, u in enumerate(unidades, 1):
        if u["id"] in done:
            continue
        try:
            res, masked = traduzir_unidade(prot, u, args.modelo, args.max_tentativas)
        except OllamaError as exc:
            print("ERRO FATAL no Ollama:", exc)
            raise SystemExit(2)
        res.update({
            "id": u["id"], "arquivo": u["arquivo"], "indice": u["indice"],
            "categoria": u.get("piloto_categoria", ""), "modelo": args.modelo,
            "prompt_versao": PROMPT_VERSAO, "glossario_versao": gloss_ver,
        })
        with open(saida, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(res, ensure_ascii=False) + "\n")
        done[u["id"]] = res
        stats[res["status"]] += 1
        feitos_nesta += 1
        if i % 10 == 0 or i == n_total or res["status"] != "ok":
            print("[%3d/%3d] ok=%d falha=%d | ultimo: %s %.1fs (%d tent.)" % (
                i, n_total, stats["ok"], stats["falha"], res["status"], res["tempo_s"], res["tentativas"]), flush=True)
        if args.pausa:
            time.sleep(args.pausa)

    # grava ordem da entrada, mesmo com retomada
    finais = [done[u["id"]] for u in unidades if u["id"] in done]
    salvar_jsonl(saida, finais)
    ok = sum(1 for r in finais if r["status"] == "ok")
    falhas = [r for r in finais if r["status"] != "ok"]
    resumo = {
        "modelo": args.modelo, "prompt_versao": PROMPT_VERSAO, "glossario_versao": gloss_ver,
        "total": len(finais), "ok": ok, "falhas": len(falhas),
        "tempo_total_s": round(time.time() - t_all, 1),
        "tempo_medio_ok_s": round(sum(r["tempo_s"] for r in finais if r["status"] == "ok") / max(1, ok), 2),
        "tentativas": dict(Counter(r["tentativas"] for r in finais)),
        "falhas_detalhe": [{"id": r["id"], "erros": r["erros"], "bruto": r["bruto"][:200]} for r in falhas],
    }
    (REPORTS_DIR / "piloto_resumo.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=1), encoding="utf-8")
    print("FIM: %d/%d ok | falhas=%d | media=%.2fs | total=%.0fs" % (
        ok, len(finais), len(falhas), resumo["tempo_medio_ok_s"], resumo["tempo_total_s"]))
    for r in falhas[:10]:
        print("  FALHA", r["id"], r["erros"], "|", r["bruto"][:100])
    print("Saida:", saida)


if __name__ == "__main__":
    main()
