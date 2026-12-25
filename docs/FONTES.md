# Fontes `.font`: referência técnica e situação atual

Nesta versão do patch **nenhum arquivo `.font` é alterado**: o aplicador substitui apenas strings em `Boot.vol` e usa as 24 fontes originais do jogo intactas. Este documento mantém as descobertas sobre o formato para quem quiser, no futuro, gerar fontes próprias corretamente.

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
  `w, h, x, y, offset_dados` (camada de contorno/sombra; `x`/`y` costumam ser `-raio` da fonte).
- Os dados ficam após as duas tabelas; os offsets são absolutos no arquivo e os blobs são recortados pelos offsets vizinhos.
- O cabeçalho também tem campos de métricas/versão (ex.: `0x1c`, `0x20`); eles são preservados por fonte. Não os copie de outra fonte de tamanho diferente.

## 2. LUT (tabela de busca por buckets)

A região `0x0C..0x10` contém um array de `u16` com os limites dos buckets (o último valor é `count`). O jogo usa essa tabela para localizar o glifo pelo codepoint.

- Fontes de diálogo/UI: 32 buckets.
- `UiColorButton*`: 4 buckets (usadas nos botões coloridos; só aceitam maiúsculas e não têm `J`, `V`, `X`, `Ç` nem a maioria dos acentos).

Para adicionar um glifo novo é obrigatório inserir o registro no bucket correto e atualizar a LUT, `count`, `u32@0x24` e `u32@0x28`. Apenas anexar no fim da tabela não funciona.

## 3. Dados dos glifos

- Os glifos originais usam um formato **comprimido proprietário** do motor do jogo.
- **Importante:** tentamos gerar glifos novos em raw 4bpp (2 pixels por byte, nibble alto primeiro) e o jogo dava `Runtime Error` ao renderizar esses glifos. Portanto raw 4bpp **não é um formato válido** para substituir os blobs originais.
- Para uma futura versão com fontes próprias, será necessário decodificar/codificar o formato nativo dos blobs originais (ou usar outro caminho validado no jogo) antes de alterar qualquer `.font`.

## 4. O que falta nas fontes originais para PT-BR

- As 17 fontes de diálogo/UI e `BossName` já têm `ç/Ç`, `á/à/â/é/ê/í/ó/ô/ú` etc., mas **não têm** `Ã`, `Õ`, `ã`, `õ`.
- As 6 fontes `UiColorButton*` não têm `J`, `Ç`, `Õ` (além de `V`/`X` e acentos em geral).

Por isso, a versão atual do patch usa uma grafia simplificada (sem tils em todo o texto, sem cedilha nos menus e com `EXIT GAME` → `SAIR`). É o **known issue de acentuação** documentado no README.

## 5. Situação do gerador experimental

O gerador vetorial experimental (`gerar_fontes_ptbr.py`) e as fontes raw geradas por ele **não fazem parte deste repositório**; ficaram guardados apenas em backup local para retomada futura. Eles não devem ser usados em release até que o formato nativo dos glifos seja implementado e validado no jogo.

## 6. Ferramenta de inspeção

`tools/extract_fonts.py` continua disponível para extrair as fontes originais de um `.data` para inspeção:

```powershell
python tools\extract_fonts.py "original files\ShantaeCurse.data" --out local_assets\fonts_orig
```
