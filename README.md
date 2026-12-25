# Shantae and the Pirate's Curse — Translation Toolkit

**Status: WIP / milestone PT-BR concluído (2.886/2.886 textos em escopo).**

Pipeline reproduzível para traduzir *Shantae and the Pirate's Curse* (PC, v1.03) usando um modelo local no Ollama, revisar/editar as traduções por CSV e gerar/aplicar um patch que altera textos e fontes dentro de `Boot.vol`.

> **Nenhum arquivo `.data` do jogo é distribuído neste repositório.** O repositório não contém o jogo original, backups nem o `.data` traduzido (434 MB). Para usar o patch você precisa de uma cópia legal do `ShantaeCurse.data` original v1.03. As 24 fontes `.font` geradas pelo gerador próprio, o `patch.json` e os demais arquivos de `locales/pt-BR/` e `dist/pt-BR/` são mantidos aqui para a comunidade usar com uma cópia legal do jogo; eles não incluem o `.data` completo.

## Estado atual (milestone PT-BR)

- Original suportado: v1.03, 434.481.614 bytes, SHA-256 `5e214de3cf59df82ede424e9c1da6f708dfae862466b72e91105d2ae3eb13cc1`.
- Tradução PT-BR: **2.886/2.886** textos em escopo, zero erros de validação, zero avisos; 2.743 strings alteradas em 8 arquivos `.text`.
- Fontes: **24 arquivos `.font`** gerados por `tools/gerar_fontes_ptbr.py` a partir do `.data` original v1.03, com glifos compostos a partir dos bitmaps originais da própria fonte (`Ã/ã/Õ/õ` = letra-base original + til original de `ñ/Ñ`; `ã` em `BossName.font`; `J/Ç/Õ` nas 6 `UiColorButton*` = `J` original da família `UiNormal*`, `C` original + cedilha original de `ç`, `O` original + til original de `Ñ`), preservando todos os glifos originais e usando o formato RLE comprimido nativo das `.font`.
- Patch pré-gerado: `dist/pt-BR/patch.json` + `dist/pt-BR/aplicar_patch.py` + `dist/pt-BR/LEIA-ME.txt`.
- Arquivo traduzido de teste (gerado localmente, **não versionado**): `dist/pt-BR/ShantaeCurse.pt-BR.data`, 434.572.784 bytes, SHA-256 `7a9845cd01b4c12f12ab799456b4192462d3f2d103fa6f5e6bb43f69f50e89d3`.
- QA: `locales/pt-BR/reports/qa_final.json`; revisão lado a lado: `locales/pt-BR/out/revisao_completa.html`.

### Known issues (aceitos neste WIP)

1. **Validação em jogo**: o patch foi testado no menu de seleção de save (`OPÇÕES`/`SAIR DO JOGO` com `Ç`, `Õ` e `J`), no menu principal e em gameplay, sem crash. Recomenda-se conferir também textos com `[FFFF00]`, diálogos longos, loja, saves e bosses antes de redistribuir.
2. **Nome do jogo**: a string `Desktop.text[0]` (`Shantae and the Pirate's Curse`) foi mantida em inglês. Traduzi-la fez o jogo fechar ao abrir o menu; portanto essa linha está fora de escopo e não deve ser alterada.
3. **Outros idiomas**: as fontes geradas cobrem os glifos extras do PT-BR; um novo idioma pode precisar de glifos adicionais no mesmo formato RLE nativo (veja `docs/FONTES.md` e `docs/NOVO_IDIOMA.md`).
4. **Revisão humana**: a base foi traduzida por modelo local (`translategemma:12b`) com glossário, validação e overrides manuais; uma revisão de estilo/naturalidade ainda é recomendada.

## Estrutura do repositório

```text
pipeline/                 # código do pipeline (Python 3.10+, só biblioteca padrão)
locales/
  pt-BR/
    config/               # glossario.json, personagens.json, estilo.md, overrides.json
    data/                 # unidades.jsonl, traducao_final.jsonl
    out/                  # traducao_completa.jsonl, revisao_completa.csv/html
    reports/              # qa_final.json, resumos
    fonts/                # 24 fontes .font geradas (glifos PT-BR + originais preservados)
    editar_traducao.csv   # CSV revisavel (coluna "traducao")
    LEIA-ME.txt           # template do LEIA-ME do jogador
dist/
  pt-BR/                  # patch.json, aplicar_patch.py, aplicar_patch_pt-BR.exe,
                          # LEIA-ME.txt, resumo_patch.json
                          # (ShantaeCurse.pt-BR.data é gerado localmente e ignorado pelo Git)
scripts/
  setup_ollama.ps1        # instala o Ollama no Windows e baixa o modelo
  setup_ollama.cmd        # atalho para executar o .ps1 com duplo clique
  build_patch_exe.ps1     # gera o aplicar_patch_pt-BR.exe (patch embutido)
tools/
  extract_fonts.py        # extrai .font de um ShantaeCurse.data (inspecao)
  gerar_fontes_ptbr.py    # gera as 24 fontes PT-BR (RLE nativo) a partir do .data original
  aplicar_patch_exe.py    # wrapper/CLI usado para gerar o executavel
docs/
  FLUXO.md                # fluxo completo de traducao, geracao e aplicacao do patch
  NOVO_IDIOMA.md          # como adicionar outro idioma
  FONTES.md               # formato .font, LUT/buckets e RLE comprimido dos glifos
  OLLAMA.md               # instalacao e uso do Ollama no Windows
aplicar_patch.py          # aplicador standalone (stdlib, tambem copiado para dist/pt-BR/)
```

## Requisitos

- Python 3.10+ (o pipeline e o aplicador usam apenas a biblioteca padrão; não há dependências `pip` para rodar).
- PyInstaller (`pip install -r requirements-build.txt`) é necessário apenas para reconstruir o `aplicar_patch_pt-BR.exe`; o executável já está pronto em `dist/pt-BR/` e não exige Python.
- Para traduzir com modelo local: Ollama. No Windows, use `scripts/setup_ollama.ps1`.
- Modelo padrão: `translategemma:12b` (~8,1 GB; recomendado GPU com 16 GB VRAM, mas roda em CPU/RAM com menos desempenho).
- Cópia original do jogo v1.03 em `original files/ShantaeCurse.data` ou aponte `SHANTAE_ORIGINAL_DATA` para o caminho do arquivo.

## Início rápido (PT-BR)

```powershell
# 1) Instalar/verificar Ollama e baixar o modelo (Windows)
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\setup_ollama.ps1

# 2) Colocar o original em "original files\ShantaeCurse.data" (ou definir SHANTAE_ORIGINAL_DATA)
$env:SHANTAE_LOCALE = "pt-BR"   # padrao; pode omitir para pt-BR
$env:SHANTAE_ORIGINAL_DATA = "C:\caminho\ShantaeCurse.data"

# 3) Editar traducoes manualmente (opcional)
python -m pipeline.editar exportar          # cria locales\pt-BR\editar_traducao.csv
# edite SOMENTE a coluna "traducao" no CSV e rode:
python -m pipeline.editar aplicar           # valida CSV, QA, gera patch e copia .data de teste

# 4) Ou gerar fontes e patch diretamente a partir do estado atual
python tools\gerar_fontes_ptbr.py --out locales\pt-BR\fonts
python -m pipeline.exportar_revisao
python -m pipeline.gerar_patch

# 5) Aplicar o patch no original (o patch.json fica ao lado do aplicar_patch.py)
python dist\pt-BR\aplicar_patch.py ShantaeCurse.data --out ShantaeCurse.pt-BR.data
# ou aplicar direto, criando backup .original.bak:
python dist\pt-BR\aplicar_patch.py ShantaeCurse.data --in-place

# Alternativa Windows sem Python: aplica direto no ShantaeCurse.data (cria .original.bak)
dist\pt-BR\aplicar_patch_pt-BR.exe ShantaeCurse.data
# para gerar um arquivo separado sem modificar o original:
dist\pt-BR\aplicar_patch_pt-BR.exe ShantaeCurse.data --out ShantaeCurse.pt-BR.data
```

O `aplicar_patch_pt-BR.exe` tem o `patch.json` embutido (7,59 MB). Quando o arquivo informado se chama `ShantaeCurse.data` e `--out` não é usado, ele aplica direto no arquivo (criando backup `.original.bak`); use `--out` para gerar um arquivo separado sem modificar o original. Também aceita `--in-place`, `--patch` (patch externo) e `--no-pause`. Sem argumentos, ele pergunta o caminho do `ShantaeCurse.data` (pode arrastar o arquivo para a janela). Para reconstruir o executável depois de alterar o patch:

```powershell
python -m pip install -r requirements-build.txt
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build_patch_exe.ps1
```

O `dist/pt-BR/patch.json` já vem pré-gerado no repositório; para apenas aplicar o patch não é necessário rodar a tradução. Para regenerá-lo, o `pipeline.gerar_patch` valida o original, aplica o payload no próprio `aplicar_patch.py` e confere o resultado de forma independente.

## Editar traduções manualmente (CSV)

1. `python -m pipeline.editar exportar` cria `locales/pt-BR/editar_traducao.csv` (use `--forcar` para recriar).
2. Abra no Excel/LibreOffice (separador `;`, UTF-8) ou editor de texto. Edite **somente** a coluna `traducao`. Não altere `id`, `ingles` nem tags `[FFFF00]...[/FFFF00]`.
3. `python -m pipeline.editar aplicar` valida as linhas, grava os ajustes em `locales/pt-BR/config/overrides.json`, reaplica overrides sem chamar o modelo, regenera QA/revisão/patch e atualiza a cópia de teste `ShantaeCurse.data` na raiz.

> `python -m pipeline.gerar_patch` isolado **não** lê o CSV; ele usa `locales/pt-BR/data/traducao_final.jsonl`. Use `pipeline.editar aplicar` (ou rode `traduzir_completo` → `exportar_revisao` → `gerar_patch`) depois de editar o CSV.

## Aplicar o patch

```powershell
python dist\pt-BR\aplicar_patch.py <ShantaeCurse.data original> [patch.json] [--out ShantaeCurse.pt-BR.data]
python dist\pt-BR\aplicar_patch.py <ShantaeCurse.data original> --in-place   # cria .original.bak
```

O aplicador usa apenas biblioteca padrão do Python, confere tamanho/SHA-256 do original v1.03, altera apenas `Boot.vol` dentro do `.data` e verifica strings e fontes após aplicar. O `patch.json` contém as strings alteradas e as 24 fontes `.font` geradas pelo projeto.

## Documentação

- [`docs/FLUXO.md`](docs/FLUXO.md) — fluxo completo de extração, tradução, QA, edição, geração e aplicação do patch.
- [`docs/NOVO_IDIOMA.md`](docs/NOVO_IDIOMA.md) — como adicionar outro idioma/locale.
- [`docs/FONTES.md`](docs/FONTES.md) — formato dos `.font`, tabela LUT/buckets, armadilhas e issues conhecidas.
- [`docs/OLLAMA.md`](docs/OLLAMA.md) — instalação/uso do Ollama no Windows e solução de problemas.
- [`dist/pt-BR/LEIA-ME.txt`](dist/pt-BR/LEIA-ME.txt) — instruções para quem vai jogar (aplicar o patch).

## Licença e direitos

O código do pipeline e a documentação são fornecidos como estão, para fins de tradução de fãs. *Shantae and the Pirate's Curse* e seus assets (textos, fontes, imagens, áudio) pertencem aos seus respectivos detentores. Este repositório não distribui o jogo nem arquivos `.data`; use somente com uma cópia legal do jogo.
