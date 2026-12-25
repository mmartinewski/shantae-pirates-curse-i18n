# Fluxo de tradução, geração e aplicação do patch

Este documento descreve o pipeline completo para um idioma/locale. O locale padrão é `pt-BR`; todos os arquivos linguísticos ficam em `locales/<locale>/` e os artefatos finais em `dist/<locale>/`. Use `SHANTAE_LOCALE=<locale>` para escolher outro idioma (veja `NOVO_IDIOMA.md`).

## 0. Pré-requisitos

- Python 3.10+ (o pipeline usa apenas a biblioteca padrão).
- Original do jogo v1.03:
  - caminho padrão: `original files/ShantaeCurse.data`
  - ou variável `SHANTAE_ORIGINAL_DATA=<caminho>`
  - tamanho/SHA-256 conferidos em `pipeline/dados.py` (`ORIGINAL_SIZE`, `ORIGINAL_SHA256`).
- Para traduzir com modelo local: Ollama + modelo (veja `OLLAMA.md` e `scripts/setup_ollama.ps1`).
- Nenhum `.data` do jogo é versionado no Git; o original e o `.data` gerado são arquivos locais.

## 1. Estrutura de um locale

```text
locales/<locale>/
  config/
    glossario.json      # termos canonicos, formas obrigatorias/proibidas/estilo
    personagens.json    # nomes canonicos, aliases, genero, voz
    estilo.md           # guia de estilo
    overrides.json      # ajustes manuais por id/prefixo
  data/
    unidades.jsonl      # unidades extraidas do jogo (fonte em ingles + metadados)
    traducao_final.jsonl# saida consolidada da traducao + QA
    piloto.jsonl        # opcional (gerado pelo preparar)
  out/
    traducao_completa.jsonl  # cache/resultado por unidade (retomavel)
    revisao_completa.csv     # revisao lado a lado
    revisao_completa.html
  reports/
    qa_final.json
    traducao_completa_resumo.json
    unidades_resumo.json
  fonts/                # arquivos .font corrigidos (substituidos no Boot.vol)
  editar_traducao.csv   # CSV de edicao manual (coluna "traducao")
  LEIA-ME.txt           # template do LEIA-ME para o jogador
```

## 2. Extração/preparação das unidades

```powershell
$env:SHANTAE_LOCALE = "pt-BR"
python -m pipeline.preparar
```

- Lê o original, extrai os textos dos 8 arquivos de gameplay (`TEXT_FILES` em `pipeline/config.py`).
- Gera `locales/<locale>/data/unidades.jsonl` e o piloto (`data/piloto.jsonl`).
- No PT-BR: 2.922 unidades, 2.886 em escopo; 36 de créditos/título ficam `fora_escopo`.
- A unidade `Desktop:0000:84ac819d` (`Shantae and the Pirate's Curse`) é `fora_escopo` por `titulo_original` e **não deve ser traduzida** (traduzi-la faz o jogo fechar).

## 3. Mascaramento, prompt, validação e pós-processamento

O pipeline protege nomes/termos e tags antes de chamar o modelo:

1. `pipeline/mascarar.py`:
   - substitui termos do glossário por marcadores tipados (`[M#]`, `[F#]`, `[MP#]`, `[FP#]`, `[P#]`);
   - trechos coloridos com termos do glossário viram um marcador com a tag final;
   - demais trechos coloridos viram `**...**`;
   - prefixos de voz `#vo_... #` ficam fora do texto enviado ao modelo.
2. `pipeline/prompt.py`: monta o prompt com contexto e regras antes do cabeçalho de tradução.
3. `pipeline/validacao.py`: validação dura (marcadores, `**`, tags de cor, prefixo de voz, termos proibidos, artefatos, etc.).
4. `pipeline/posprocessamento.py`: ajustes leves de texto (ex.: contrações PT-BR e pontuação em tags).

Esses quatro módulos contêm regras específicas de PT-BR; para outro idioma, adapte-os (veja `NOVO_IDIOMA.md`).

## 4. Tradução completa com Ollama

```powershell
python -m pipeline.traduzir_completo --modelo translategemma:12b
```

- Retomável: lê `locales/<locale>/out/traducao_completa.jsonl`; unidades já `ok` cujo texto bate com o override atual são puladas (não chamam o modelo).
- Overrides de `config/overrides.json` são reaplicados sem chamar o modelo quando mudam.
- Opções úteis: `--refazer` (recomeça), `--arquivo Conversations.text`, `--limite 50`, `--saida <arquivo.jsonl>`, `--max-tentativas`, `--progresso`, `--pausa`.
- Saída padrão: `locales/<locale>/out/traducao_completa.jsonl`; resumo em `locales/<locale>/reports/traducao_completa_resumo.json`.
- O modelo precisa estar disponível no Ollama; veja `OLLAMA.md`.

## 5. Consolidação, QA e revisão

```powershell
python -m pipeline.exportar_revisao
```

- Gera `locales/<locale>/data/traducao_final.jsonl` (somente unidades em escopo).
- Revalida cada texto e grava `locales/<locale>/reports/qa_final.json`.
- Gera `locales/<locale>/out/revisao_completa.csv` e `.html`.
- No estado atual do PT-BR: 2.886/2.886, 0 erros, 0 avisos, 0 inconsistências para o mesmo falante.

## 6. Edição manual pelo CSV

```powershell
python -m pipeline.editar exportar            # cria/nao sobrescreve o CSV
python -m pipeline.editar exportar --forcar   # recria o CSV a partir de traducao_final.jsonl
```

1. Abra `locales/<locale>/editar_traducao.csv` (separador `;`, UTF-8).
2. Edite **somente** a coluna `traducao`. Não altere `id`, `ingles` nem tags `[FFFF00]...[/FFFF00]`.
3. Aplique:

```powershell
python -m pipeline.editar aplicar
```

O `aplicar` valida as linhas alteradas, salva em `config/overrides.json`, reaplica overrides, regenera `traducao_final.jsonl`, QA, revisão, patch e copia o `.data` gerado para `ShantaeCurse.data` na raiz (cópia de teste). Linhas inválidas são listadas e não aplicadas.

> Observação: `python -m pipeline.gerar_patch` isolado lê `locales/<locale>/data/traducao_final.jsonl`; ele **não** lê o CSV. Depois de editar o CSV, use `pipeline.editar aplicar` ou rode `traduzir_completo` → `exportar_revisao` → `gerar_patch`.

## 7. Geração do patch

```powershell
python -m pipeline.gerar_patch
```

- Lê `data/traducao_final.jsonl`, valida o original v1.03 e usa o próprio `aplicar_patch.py` como fonte de verdade.
- Payload `dist/<locale>/patch.json`:
  - `traducoes`: somente strings alteradas, por arquivo/índice/chave;
  - `arquivos_binarios`: 24 fontes `.font` de `locales/<locale>/fonts/` (zlib + base64, com tamanho, SHA-256 e número de glifos);
  - `arquivo_original`: tamanho e SHA-256 do v1.03.
- Verificações independentes: somente `Boot.vol` mudou; arquivos não modificados permanecem idênticos; strings e fontes finais batem; reaplicar no original é determinístico.
- Saídas em `dist/<locale>/`:
  - `ShantaeCurse.<locale>.data` — arquivo completo traduzido (gerado localmente; grande, ignorado pelo Git);
  - `patch.json` — payload do patch;
  - `aplicar_patch.py` — cópia do aplicador standalone;
  - `LEIA-ME.txt` — instruções atualizadas a partir do template do locale;
  - `resumo_patch.json` — hashes, tamanhos e verificações.
- O `gerar_patch` atualiza o `LEIA-ME.txt` (tamanho/hash/contagens) a partir de `locales/<locale>/LEIA-ME.txt`.
- Para o PT-BR também existe `dist/pt-BR/aplicar_patch_pt-BR.exe`, gerado por `scripts/build_patch_exe.ps1` com PyInstaller (`pip install -r requirements-build.txt`): é um executável Windows standalone (sem Python) com o `patch.json` embutido. Depois de alterar o patch, rode `python -m pipeline.gerar_patch` e reconstrua o `.exe`.

## 8. Aplicação do patch

Com Python:

```powershell
# gerar um arquivo traduzido separado
python dist\pt-BR\aplicar_patch.py ShantaeCurse.data --out ShantaeCurse.pt-BR.data

# aplicar direto no arquivo (cria ShantaeCurse.data.original.bak na primeira vez)
python dist\pt-BR\aplicar_patch.py ShantaeCurse.data --in-place
```

Windows sem Python (executável standalone com `patch.json` embutido):

```powershell
# opção 1: feche o jogo, dê dois cliques em aplicar_patch_pt-BR.exe e informe/arraste o ShantaeCurse.data
# opção 2: arraste o ShantaeCurse.data original para cima do .exe
# opção 3: terminal (por padrao aplica direto no ShantaeCurse.data e cria .original.bak)
dist\pt-BR\aplicar_patch_pt-BR.exe ShantaeCurse.data
# para gerar um arquivo separado sem modificar o original:
dist\pt-BR\aplicar_patch_pt-BR.exe ShantaeCurse.data --out ShantaeCurse.pt-BR.data
```

- Quando o arquivo se chama `ShantaeCurse.data` e `--out` não é informado, o executável aplica direto no arquivo e cria o backup `ShantaeCurse.data.original.bak`. Use `--out` se quiser um arquivo separado.
- O executável tem o `patch.json` embutido; `--patch <arquivo>` permite usar um patch externo e `--no-pause` evita aguardar Enter.
- O patch padrão do `aplicar_patch.py` é `patch.json` ao lado do script; também é possível passar o caminho explicitamente.
- O aplicador confere tamanho e SHA-256 do original; se não for exatamente a v1.03, aborta.
- Ele substitui as strings e os arquivos `.font` do payload dentro do `Boot.vol`, reconstrói os índices do `.data` e verifica o resultado. Os outros 572 `.vol` ficam intactos.
- Para testar no jogo, copie o arquivo gerado para o lugar do `ShantaeCurse.data` original (mantenha backup).

## 9. Fontes

As 24 fontes ficam em `locales/<locale>/fonts/` e são geradas por `tools/gerar_fontes_ptbr.py` a partir do `.data` original v1.03. O gerador preserva todos os glifos originais byte a byte e adiciona `Ã/ã/Õ/õ` nas 17 fontes de diálogo/UI, `ã` em `BossName.font` e `J/Ç/Õ` nas 6 `UiColorButton*`, codificando os bitmaps 4bpp no formato RLE comprimido nativo das `.font`.

```powershell
python tools\gerar_fontes_ptbr.py --out locales\pt-BR\fonts
```

Depois de regerar as fontes, rode `python -m pipeline.gerar_patch` (e reconstrua o `.exe`). Os detalhes do formato, da LUT/buckets, do RLE de glifos e das métricas estão em `FONTES.md`.

## 10. Checklist de teste no jogo

- Menu principal/seleção de save: `OPÇÕES`, `SAIR DO JOGO`, `APAGAR`, `COPIAR` (glifos `Ç`, `Õ` e `J` novos).
- Diálogos: `não`, `ações`, `CORAÇÃO`, `CORAÇÕES`, `GÊNIA`, `POÇÃO`, `Barão`.
- Menus: pausa, inventário, loja, saves, bosses.
- Confirmar que o jogo não fecha ao abrir o menu (não alterar `Desktop.text[0]`).
- Se encontrar texto estranho, anote o ID (ex.: `Conversations:1676`) em `out/revisao_completa.html` ou `data/traducao_final.jsonl`, ajuste no CSV e rode `pipeline.editar aplicar`.
