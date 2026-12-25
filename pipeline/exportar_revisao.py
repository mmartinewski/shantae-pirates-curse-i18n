"""Consolida unidades + traducao completa, revalida e gera arquivos de revisao.

Uso:
  python -m pipeline.exportar_revisao
  python -m pipeline.exportar_revisao --resultado saidas/traducao_completa.jsonl
"""
from __future__ import annotations

import argparse
import csv
import html
import json
from collections import Counter, defaultdict
from pathlib import Path

from .config import (
    UNIDADES_PATH, SAIDAS_DIR, REPORTS_DIR, DATA_DIR, ensure_dirs,
)
from .dados import carregar_jsonl, salvar_jsonl
from .validacao import validate

ARQ_FINAL = DATA_DIR / "traducao_final.jsonl"


def _id(u):
    return u["id"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--unidades", default=str(UNIDADES_PATH))
    ap.add_argument("--resultado", default=str(SAIDAS_DIR / "traducao_completa.jsonl"))
    ap.add_argument("--prefixo_saida", default=str(SAIDAS_DIR / "revisao_completa"))
    args = ap.parse_args()
    ensure_dirs()

    unidades = carregar_jsonl(args.unidades)
    resultados = {r["id"]: r for r in carregar_jsonl(args.resultado)}
    finais = []
    faltando = []
    falhas = []
    por_id = {}
    for u in unidades:
        if u.get("fora_escopo"):
            continue
        r = resultados.get(u["id"])
        if r is None:
            faltando.append(u["id"])
            continue
        if r.get("status") != "ok" or not (r.get("pt") or "").strip():
            falhas.append((u, r))
            continue
        pt = r["pt"].strip()
        val = validate(u["ingles"], pt, u.get("personagem", ""), u.get("genero", ""))
        reg = {
            "id": u["id"], "arquivo": u["arquivo"], "indice": u["indice"], "chave": u["chave"],
            "grupo": u["grupo"], "ingles": u["ingles"], "pt": pt,
            "personagem": u.get("personagem", ""), "genero": u.get("genero", ""),
            "origem": r.get("origem", "modelo"), "avisos": list(dict.fromkeys(list(r.get("avisos", [])) + val["avisos"])),
            "erros": val["erros"], "ajustes": r.get("ajustes", []),
        }
        finais.append(reg)
        por_id[reg["id"]] = reg

    salvar_jsonl(ARQ_FINAL, finais)

    # QA agregado
    erros_finais = [r for r in finais if r["erros"]]
    com_avisos = [r for r in finais if r["avisos"]]
    avisos_cnt = Counter(a.split(":")[0] for r in finais for a in r["avisos"])
    # consistencia: mesmo EN + mesmo falante/genero com traducoes diferentes
    assinaturas = defaultdict(set)
    for r in finais:
        if r["arquivo"] == "Conversations.text":
            assinaturas[(r["ingles"], r["personagem"], r["genero"])].add(r["pt"])
    inconsistentes = [(k[0], k[1], k[2], sorted(v)) for k, v in assinaturas.items() if len(v) > 1]
    # mesmo EN com traducoes diferentes (qualquer contexto)
    by_en = defaultdict(set)
    for r in finais:
        by_en[r["ingles"]].add(r["pt"])
    variantes_en = [(en, sorted(pts)) for en, pts in by_en.items() if len(pts) > 1]

    resumo = {
        "unidades_em_escopo": len(finais) + len(faltando) + len(falhas),
        "traduzidas": len(finais),
        "faltando": len(faltando),
        "falhas": len(falhas),
        "com_erro_validacao": len(erros_finais),
        "com_avisos": len(com_avisos),
        "avisos": dict(avisos_cnt.most_common()),
        "inconsistentes_mesmo_falante": len(inconsistentes),
        "inconsistentes_exemplos": [{"en": x[0], "personagem": x[1], "genero": x[2], "variantes": x[3]} for x in inconsistentes[:30]],
        "variantes_por_en": len(variantes_en),
        "variantes_exemplos": [{"en": x[0], "variantes": x[1]} for x in variantes_en[:30]],
        "faltando_ids": faltando[:50],
        "falhas_detalhe": [{"id": u["id"], "erros": r.get("erros", [])} for u, r in falhas[:50]],
    }
    (REPORTS_DIR / "qa_final.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=1), encoding="utf-8")

    # CSV revisavel
    csv_path = Path(args.prefixo_saida).with_suffix(".csv")
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "arquivo", "indice", "personagem", "genero", "ingles", "pt_br", "origem", "avisos", "status"])
        for r in finais:
            w.writerow([r["id"], r["arquivo"], r["indice"], r["personagem"], r["genero"], r["ingles"], r["pt"],
                        r["origem"], "; ".join(r["avisos"]), "revisar" if (r["avisos"] or r["erros"]) else "ok"])

    # HTML de revisao
    def esc(s):
        return html.escape(s or "")

    parts = ["""<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8">
<title>Revisão completa PT-BR — Shantae and the Pirate's Curse</title>
<style>
body{font-family:Segoe UI,Arial,sans-serif;background:#15171c;color:#e9e9e9;margin:0;padding:24px}
h1{font-size:22px;margin:0 0 6px}h2{font-size:17px;margin-top:32px;border-bottom:1px solid #3b3f48;padding-bottom:6px}
.sub{color:#9aa4b2;margin:0 0 14px}
#filtro{width:100%;box-sizing:border-box;padding:10px 12px;margin:8px 0 16px;background:#1e222a;color:#eee;border:1px solid #3b3f48;border-radius:6px}
table{border-collapse:collapse;width:100%;font-size:14px;margin-top:8px}
td,th{padding:7px 10px;border-bottom:1px solid #2a2e36;vertical-align:top}
th{text-align:left;color:#aab3c0;background:#1c2027;position:sticky;top:0}
.num{color:#78828f;white-space:nowrap;width:54px}.who{color:#e8c37a;width:140px;font-size:12px}
.en{width:42%;color:#cfd8e3}.pt{width:42%;color:#b8f0c0}
.ok{color:#8fd3a6;font-size:12px}.warn{color:#ffd166;font-size:12px}.fail{color:#ff7b72;font-size:12px}
.tag{color:#d7a6ff;font-family:Consolas,monospace;font-size:12px}
</style></head><body>
<h1>Revisão completa PT-BR — Shantae and the Pirate's Curse</h1>
"""]
    parts.append("<p class='sub'>%d linhas traduzidas · %d com aviso · %d erros de validação · %d faltando · %d falhas. Use o campo abaixo para filtrar por palavra.</p>" % (
        len(finais), len(com_avisos), len(erros_finais), len(faltando), len(falhas)))
    parts.append("<input id='filtro' placeholder='Filtrar por texto, personagem, ID...'>")
    parts.append("""<script>
document.getElementById('filtro').addEventListener('input',function(){
  var q=this.value.toLowerCase();
  document.querySelectorAll('tbody tr').forEach(function(tr){tr.style.display = tr.innerText.toLowerCase().indexOf(q)>=0 ? '' : 'none';});
});
</script>""")
    por_arq = defaultdict(list)
    for r in finais:
        por_arq[r["arquivo"]].append(r)
    for arq, linhas in por_arq.items():
        parts.append("<h2>%s (%d)</h2><table><thead><tr><th>#</th><th>Quem fala</th><th>Original (EN)</th><th>Tradução (PT-BR)</th><th>Checagem</th></tr></thead><tbody>" % (esc(arq), len(linhas)))
        for r in linhas:
            who = "—"
            if r["personagem"]:
                who = "%s (%s)" % (r["personagem"], {"f": "fem.", "m": "masc."}.get(r["genero"], "gên. não conf."))
            if r["erros"]:
                chk = "<span class='fail'>ERRO: %s</span>" % esc("; ".join(r["erros"]))
            elif r["avisos"]:
                chk = "<span class='warn'>⚠ %s</span>" % esc("; ".join(r["avisos"]))
            else:
                chk = "<span class='ok'>OK</span>"
            parts.append("<tr><td class='num'>%s</td><td class='who'>%s</td><td class='en'>%s</td><td class='pt'>%s</td><td>%s</td></tr>" % (
                esc(r["id"].split(":")[1]), esc(who), esc(r["ingles"]), esc(r["pt"]), chk))
        parts.append("</tbody></table>")
    parts.append("</body></html>")
    html_path = Path(args.prefixo_saida).with_suffix(".html")
    html_path.write_text("".join(parts), encoding="utf-8")

    print("Finais: %d | faltando=%d falhas=%d | erros_validacao=%d | com_avisos=%d" % (
        len(finais), len(faltando), len(falhas), len(erros_finais), len(com_avisos)))
    print("Inconsistentes (mesmo EN/falante/genero): %d | EN com variantes: %d" % (len(inconsistentes), len(variantes_en)))
    print("Avisos:", dict(avisos_cnt.most_common(8)))
    print("Arquivos:", ARQ_FINAL.name, csv_path.name, html_path.name)
    if avisos_cnt:
        for k, v in avisos_cnt.most_common(5):
            print("  aviso", k, v)


if __name__ == "__main__":
    main()
