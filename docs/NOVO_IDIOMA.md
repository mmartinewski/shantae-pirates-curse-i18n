# Como adicionar outro idioma

O pipeline foi organizado por **locale** (código no estilo BCP-47: `pt-BR`, `es-ES`, `fr-FR`...). Os caminhos são derivados de `SHANTAE_LOCALE`; o código do pipeline é compartilhado. Ainda há regras linguísticas específicas de PT-BR em alguns módulos (indicados abaixo) que precisam ser adaptadas — o projeto é WIP e a extração dessas regras para arquivos de locale é um próximo passo.

## 1. Criar a pasta do locale

Copie `locales/pt-BR` para `locales/<novo-codigo>` (ex.: `locales/es-ES`):

```powershell
Copy-Item -Recurse locales\pt-BR locales\es-ES
$env:SHANTAE_LOCALE = "es-ES"
```

O código usa automaticamente:

- `locales/<locale>/config/`
- `locales/<locale>/data/`
- `locales/<locale>/out/`
- `locales/<locale>/reports/`
- `locales/<locale>/fonts/`
- `locales/<locale>/editar_traducao.csv`
- `locales/<locale>/LEIA-ME.txt`
- `dist/<locale>/ShantaeCurse.<locale>.data`, `patch.json`, `resumo_patch.json`, `LEIA-ME.txt`, `aplicar_patch.py`

## 2. Limpar/ajustar os arquivos específicos do PT-BR

No novo locale:

- `config/glossario.json`: adapte termos canônicos, formas obrigatórias/proibidas e regras de estilo para o novo idioma.
- `config/personagens.json`: nomes canônicos, aliases, gênero e voz podem ser mantidos ou adaptados; os aliases ajudam a identificar o falante.
- `config/estilo.md`: reescreva o guia de estilo para o idioma.
- `config/overrides.json`: **zere** os overrides do PT-BR (ex.: `{"nota": "...", "overrides": {}}`); eles são específicos da tradução portuguesa.
- `data/traducao_final.jsonl`, `out/`, `reports/` e `editar_traducao.csv`: remova os artefatos do PT-BR (serão recriados).
- `data/unidades.jsonl`: as unidades vêm do mesmo jogo em inglês; pode manter a cópia do PT-BR ou rodar `python -m pipeline.preparar` (necessita do `.data` original).
- `LEIA-ME.txt`: traduza as instruções do jogador (o `gerar_patch` atualiza tamanho/hash/contagens automaticamente).

## 3. Adaptar as regras linguísticas do código

Estes módulos contêm regras/textos específicos de PT-BR e precisam ser revisados para o novo idioma:

- `pipeline/prompt.py`: texto do prompt e instruções ao modelo (atualmente em português, com regras de marcadores).
- `pipeline/validacao.py`: regras de validação (termos proibidos, pontuação, artefatos etc.).
- `pipeline/mascarar.py`: mascaramento de glossário/tags/prefixo de voz; a mecânica é genérica, mas os marcadores e regex de voz podem precisar de ajustes.
- `pipeline/posprocessamento.py`: ajustes de contrações/pontuação específicos de PT-BR; adapte ou desative.
- `pipeline/config.py`: `DEFAULT_LOCALE`, `MODELO_PADRAO`, `OLLAMA_URL_PADRAO`, `TEXT_FILES` (os 8 `.text` atuais), `ENGLISH_HASH` (coluna de origem) e `ORIGINAL_DATA`/`ORIGINAL_SIZE`/`ORIGINAL_SHA256` (em `pipeline/dados.py`) são do jogo v1.03 e da fonte em inglês; mantenha se a origem for a mesma.
- `pipeline/traduzir_piloto.py`: usa `validate` e `montar_prompt`; o modelo é passado por `--modelo`.

O fluxo de arquivos, CSV, QA, geração e aplicação do patch é compartilhado e não precisa ser duplicado.

## 4. Escolher o modelo

Use um modelo Ollama adequado ao par de idiomas (origem inglês → destino). Exemplos:

```powershell
ollama pull <modelo>
python -m pipeline.traduzir_completo --modelo <modelo>
```

O modelo padrão do PT-BR é `translategemma:12b`; o setup em `scripts/setup_ollama.ps1` aceita `-Model <modelo>`.

## 5. Fontes e glifos

Nesta versão o patch **não altera fontes**: ele usa as fontes originais do jogo intactas. As fontes originais já cobrem boa parte do latim (incluindo `ç`, `á`, `é`, `í`, `ó`, `ú`, `ñ` etc.), mas não têm `ã/õ/Ã/Õ` em nenhuma das 24 fontes e as `UiColorButton*` não têm `J/Ç/Õ`. Por isso o PT-BR atual usa textos sem til e menus sem cedilha. Para o novo idioma:

- Se ele usar somente caracteres já presentes nas fontes originais, não é preciso gerar fontes.
- Se precisar de caracteres ausentes, será necessário gerar fontes próprias no formato nativo do jogo (veja `FONTES.md`). O gerador experimental em raw 4bpp não funcionou: o jogo dá `Runtime Error` ao renderizar glifos nesse formato. O formato tem tabelas de glifos e uma LUT de buckets que precisa ser atualizada para o jogo encontrar os caracteres novos; não basta anexar dados ao arquivo.
- O `pipeline.gerar_patch` inclui todos os `.font` presentes em `locales/<locale>/fonts/`. Se o idioma não precisar alterar fontes, extraia as fontes originais com `python tools/extract_fonts.py <ShantaeCurse.data> --out locales/<locale>/fonts` (o patch as substituirá por versões idênticas) ou adapte o `gerar_patch` para permitir lista vazia.
- Os arquivos `.font` são derivados de assets do jogo; distribua apenas o necessário e para uso com cópia legal do jogo.

## 6. Rodar o fluxo

```powershell
$env:SHANTAE_LOCALE = "es-ES"
$env:SHANTAE_ORIGINAL_DATA = "C:\caminho\ShantaeCurse.data"

# opcional: regerar unidades (se nao copiou data/unidades.jsonl)
python -m pipeline.preparar

# traducao (retomavel; pode limitar para teste: --limite 50)
python -m pipeline.traduzir_completo --modelo <modelo>

# QA + revisao
python -m pipeline.exportar_revisao

# editar manualmente
python -m pipeline.editar exportar
# ... editar locales\es-ES\editar_traducao.csv (coluna "traducao") ...
python -m pipeline.editar aplicar

# gerar patch
python -m pipeline.gerar_patch
```

Em Linux/macOS (bash):

```bash
export SHANTAE_LOCALE=es-ES
export SHANTAE_ORIGINAL_DATA="/caminho/ShantaeCurse.data"
python -m pipeline.traduzir_completo --modelo <modelo>
python -m pipeline.exportar_revisao
python -m pipeline.gerar_patch
```

Saídas em `dist/es-ES/`; o `.data` traduzido é gerado localmente (não versionar). Aplique com:

```powershell
python dist\es-ES\aplicar_patch.py ShantaeCurse.data --out ShantaeCurse.es-ES.data
```

## 7. Observações e known issues

- **Não altere** a unidade `Desktop:0000:84ac819d` (título do jogo) no locale PT-BR; ela está fora de escopo porque a alteração faz o jogo fechar. Para outros idiomas, mantenha o título original por segurança.
- Se o novo idioma precisar de glifos extras (incluindo `ã/õ/Ã/Õ`), será necessário implementar o formato nativo dos glifos `.font` e validar no jogo; o known issue de acentuação do PT-BR está documentado no README e em `FONTES.md`.
- O código ainda não é um "pacote de idioma" 100% plug-and-play: prompt/validação/pós-processamento são PT-BR e devem ser adaptados. Contribuições para extrair essas regras para `locales/<locale>/` são bem-vindas.
