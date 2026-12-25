# Fontes `.font`: formato e geração

Nesta versão o patch inclui **24 fontes `.font` geradas pelo gerador próprio** (`tools/gerar_fontes_ptbr.py`) a partir do `.data` original v1.03. Todos os glifos originais são preservados byte a byte e apenas os glifos que faltavam para o PT-BR são desenhados e inseridos.

## 1. Estrutura observada de um `.font`

- Magic no início: `0xBAF8A21A` (`u32` em `0x00`).
- Campo `u16` em `0x06`: quantidade de glifos (`count`).
- `0x0C..0x10`: offsets da **LUT** (tabela de buckets).
- `u32` em `0x14`: `glyph_off` (início da tabela principal de glifos).
- `u32` em `0x24`: fim da tabela principal.
- `u32` em `0x28`: início da tabela secundária (contorno/sombra).
- Tabela principal: `count` registros de 20 bytes `<I6hI>` (`u32` + 6 `int16` + `u32`):
  `codepoint, w, h, margem_esquerda, margem_direita, base_vertical, reservado (0), offset_dados`.
- Tabela secundária: `count` registros de 12 bytes `<hhhhI`:
  `w, h, x, y, offset_dados` (camada de contorno/sombra).
- Os dados ficam após as duas tabelas; os offsets são absolutos no arquivo e os blobs são recortados pelos offsets vizinhos.
- O cabeçalho também tem campos de métricas/versão (ex.: `0x1c`, `0x20`); eles são preservados por fonte.

## 2. LUT (tabela de busca por buckets)

A região `0x0C..0x10` contém um array de `u16` com os limites dos buckets (o último valor é `count`). O jogo usa essa tabela para localizar o glifo pelo codepoint.

- Fontes de diálogo/UI: 32 buckets.
- `UiColorButton*`: 4 buckets (usadas nos botões coloridos; só aceitam maiúsculas e não têm `J`, `V`, `X`, `Ç` nem a maioria dos acentos).

Para adicionar um glifo novo é obrigatório inserir o registro no bucket correto e atualizar a LUT, `count`, `u32@0x24` e `u32@0x28`. Apenas anexar no fim da tabela não funciona.

## 3. Dados dos glifos (RLE 4bpp nativo)

Os blobs dos glifos são um bitmap 4bpp (um nibble por pixel, `0` = transparente, `15` = sólido, valores intermediários para antialiasing/contorno) comprimido com um RLE próprio do motor. O decodificador do jogo foi confirmado no `ShantaeCurse.exe` e validado em todos os blobs originais.

### Fluxo de nibbles

- O blob é lido como uma sequência de nibbles, **primeiro o nibble baixo de cada byte, depois o alto**.
- A saída tem exatamente `w * h` pixels (nibbles), na ordem das linhas da imagem.
- A leitura é um ciclo fixo de 4 fases, repetido até completar `w * h` pixels:

| Fase | Significado |
|------|-------------|
| 0 | corrida de `N` pixels transparentes (`0`) |
| 1 | `N` nibbles literais vindos do blob |
| 2 | corrida de `N` pixels sólidos (`15`) |
| 3 | `N` nibbles literais vindos do blob |

- Cada fase começa por um comprimento `N` em **base 8 com nibbles de continuação**: cada nibble contribui com 3 bits (`nibble & 7`); enquanto o bit `8` estiver ligado, o próximo nibble continua o número (`N = (N << 3) | (nibble & 7)`). Exemplo: 16 = dígitos base 8 `2,0` → nibbles `0xA, 0x0`.
- Nas fases 1 e 3, depois do comprimento, vêm `N` nibbles literais.
- O ciclo sempre avança de fase, mesmo quando `N = 0`.
- O codificador em `tools/gerar_fontes_ptbr.py` (`pack_rle`) implementa esse formato. Ele foi testado com round-trip em todos os **8.682 blobs originais** das 35 fontes do jogo.
- **Importante:** bitmap raw 4bpp não é aceito pelo decodificador; o jogo interpreta os bytes como comandos RLE e gera `Runtime Error` ao renderizar o glifo.

## 4. O que falta nas fontes originais para PT-BR

- As 17 fontes de diálogo/UI e `BossName` já têm `ç/Ç`, `á/à/â/é/ê/í/ó/ô/ú` etc., mas **não têm** `Ã`, `Õ`, `ã`, `õ`.
- As 6 fontes `UiColorButton*` não têm `J`, `Ç`, `Õ` (além de `V`/`X` e acentos em geral).

O gerador adiciona `ã/õ/Ã/Õ` nas 17 fontes de diálogo/UI, `ã` em `BossName.font` e `J/Ç/Õ` nas 6 `UiColorButton*` — total de 87 glifos novos. Os glifos são **compostos a partir dos bitmaps originais da própria fonte** (nada de arte vetorial aproximada):

- `ã/õ/Ã/Õ`: bitmap original da letra-base (`a`/`o`/`A`/`O`) + til recortado do `ñ`/`Ñ` original da mesma fonte, escalado e centralizado na mesma caixa de métricas do `á`/`ó`/`Á`/`Ö` de referência, mantendo traco, peso e antialiasing idênticos ao resto da fonte;
- `J` nas `UiColorButton*`: bitmap original do `J` da família `UiNormal*` de tamanho mais próximo, escalado pela altura do `O`;
- `Ç` nas `UiColorButton*`: `C` original + cedilha recortada do `ç` original da família `UiNormal*`;
- `Õ` nas `UiColorButton*`: `O` original + til recortado do `Ñ` original da família `UiNormal*`.

O contorno/sombra de cada glifo novo é gerado dilatando o bitmap final no mesmo raio das sobras da fonte. O resultado é testado no jogo (seleção de save com `OPÇÕES`/`SAIR DO JOGO`, menu principal com `Opções`, diálogos com `precaução`/`GUARDIÃ` e gameplay).

## 5. Gerador

```powershell
python tools\gerar_fontes_ptbr.py --out locales\pt-BR\fonts
python tools\gerar_fontes_ptbr.py --out reports\fontes_novas_teste --preview reports\fontes_novas_preview.png
```

O gerador lê o original em `original files/ShantaeCurse.data` (ou `SHANTAE_ORIGINAL_DATA`), preserva os blobs originais e recria o arquivo com as tabelas, LUT e blobs novos no formato RLE nativo. Depois de regerar as fontes, rode `python -m pipeline.gerar_patch` e reconstrua o `.exe`.

## 6. Ferramenta de inspeção

`tools/extract_fonts.py` extrai as fontes originais de um `.data` para inspeção:

```powershell
python tools\extract_fonts.py "original files\ShantaeCurse.data" --out local_assets\fonts_orig
```
