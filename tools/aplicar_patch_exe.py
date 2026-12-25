#!/usr/bin/env python3
"""CLI/executavel Windows que aplica o patch PT-BR ao ShantaeCurse.data original.

Uso:
  aplicar_patch_pt-BR.exe ShantaeCurse.data
  aplicar_patch_pt-BR.exe ShantaeCurse.data --out ShantaeCurse.pt-BR.data
  aplicar_patch_pt-BR.exe ShantaeCurse.data --in-place
  aplicar_patch_pt-BR.exe --patch caminho\patch.json ...
  aplicar_patch_pt-BR.exe --no-pause ...

Quando o arquivo se chama ShantaeCurse.data e --out nao e informado, o
executavel aplica o patch DIRETO no arquivo (criando .original.bak). Para
gerar um arquivo separado sem modificar o original, use --out.

Sem argumentos, pergunta o caminho do ShantaeCurse.data original (pode
arrastar o arquivo para a janela do console). O patch.json fica embutido no
executavel; use --patch para sobrescrever com um patch externo.
"""
import argparse
import json
import sys
from pathlib import Path

try:
    import aplicar_patch as ap
except Exception as exc:  # pragma: no cover - falha de empacotamento
    print("ERRO: nao foi possivel carregar o aplicador:", exc)
    raise SystemExit(1)


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def exe_dir() -> Path:
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def bundled_patch():
    base = getattr(sys, "_MEIPASS", None)
    if base:
        p = Path(base) / "patch.json"
        if p.exists():
            return p
    for p in (exe_dir() / "patch.json", exe_dir() / "dist" / "pt-BR" / "patch.json"):
        if p.exists():
            return p
    return None


def pause_if_needed(enabled: bool) -> None:
    if enabled and sys.stdin.isatty():
        try:
            input("\nPressione Enter para sair...")
        except EOFError:
            pass


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Aplica o patch de traducao PT-BR em ShantaeCurse.data (original v1.03)."
    )
    parser.add_argument("entrada", nargs="?", help="ShantaeCurse.data original v1.03")
    parser.add_argument("--out", default=None, help="gera um arquivo separado e NAO modifica a entrada")
    parser.add_argument("--in-place", action="store_true", help="sobrescreve a entrada criando backup .original.bak (padrao para ShantaeCurse.data)")
    parser.add_argument("--patch", default=None, help="patch.json externo (padrao: patch embutido no executavel)")
    parser.add_argument("--no-pause", action="store_true", help="nao aguarda Enter ao final")
    args = parser.parse_args()
    interactive = sys.stdin.isatty()

    src_arg = args.entrada
    if not src_arg:
        print("Shantae and the Pirate's Curse - Aplicador do patch PT-BR")
        print("Arraste o ShantaeCurse.data original (v1.03) para esta janela")
        print("ou digite o caminho completo e pressione Enter.")
        try:
            src_arg = input("Caminho do ShantaeCurse.data original: ").strip().strip('"').strip("'")
        except EOFError:
            src_arg = ""
        if not src_arg:
            print("Nenhum arquivo informado.")
            pause_if_needed(interactive and not args.no_pause)
            return 2

    src = Path(src_arg).expanduser()
    if not src.exists():
        # caminhos arrastados as vezes chegam entre aspas
        alt = Path(src_arg.strip().strip('"').strip("'"))
        if alt.exists():
            src = alt
        else:
            print("ERRO: arquivo nao encontrado:", src)
            pause_if_needed(interactive and not args.no_pause)
            return 1

    if args.in_place and args.out:
        print("ERRO: use --in-place OU --out, nao os dois.")
        pause_if_needed(interactive and not args.no_pause)
        return 2
    in_place = bool(args.in_place) or (args.out is None and src.name.lower() == "shantaecurse.data")

    patch_path = Path(args.patch) if args.patch else bundled_patch()
    if not patch_path or not patch_path.exists():
        print("ERRO: patch.json nao encontrado. Use --patch <caminho> ou coloque patch.json ao lado do executavel.")
        pause_if_needed(interactive and not args.no_pause)
        return 1
    try:
        payload = json.loads(patch_path.read_text(encoding="utf-8"))
    except Exception as exc:
        print("ERRO ao ler o patch:", exc)
        pause_if_needed(interactive and not args.no_pause)
        return 1

    raw = src.read_bytes()
    n_str = sum(len(v) for v in payload.get("traducoes", {}).values())
    n_font = len(payload.get("arquivos_binarios", {}))
    print("Arquivo:", src, "(%d bytes)" % len(raw))
    print("Patch: %s | %d strings | %d fontes" % (patch_path.name if not is_frozen() else "embutido", n_str, n_font))
    if in_place:
        print("Modo: aplicar direto no arquivo (backup .original.bak sera criado)")
    else:
        print("Modo: gerar arquivo separado (o original nao sera modificado)")
    print("Aplicando patch PT-BR...")
    try:
        out = ap.apply_patch(raw, payload)
    except SystemExit as exc:
        print("ERRO:", exc)
        pause_if_needed(interactive and not args.no_pause)
        return 1
    except Exception as exc:
        print("ERRO inesperado:", exc)
        pause_if_needed(interactive and not args.no_pause)
        return 1

    if in_place:
        bak = src.with_suffix(src.suffix + ".original.bak")
        if not bak.exists():
            bak.write_bytes(raw)
            print("Backup criado:", bak)
        dst = src
    else:
        dst = Path(args.out) if args.out else src.with_name("ShantaeCurse.pt-BR.data")
    dst.write_bytes(out)
    print("OK:", dst, "(%d -> %d bytes)" % (len(raw), len(out)))
    print("Patch PT-BR aplicado com sucesso.")
    if not in_place:
        print("Dica: para o jogo usar a traducao, substitua o ShantaeCurse.data por este arquivo ou rode com --in-place.")
    pause_if_needed(interactive and not args.no_pause)
    return 0


if __name__ == "__main__":
    try:
        code = main()
    except KeyboardInterrupt:
        print("\nCancelado.")
        code = 130
    raise SystemExit(code)
