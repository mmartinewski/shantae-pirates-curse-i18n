# Ollama no Windows (e uso no pipeline)

O pipeline usa o Ollama apenas para traduzir textos com um modelo local; a geração/aplicação do patch não precisa do Ollama.

## Requisitos

- Windows 10/11 (para o script de instalação). Em Linux/macOS, instale o Ollama pelo site oficial e rode os mesmos comandos `ollama pull` / `ollama serve`.
- Python 3.10+ para o pipeline (sem dependências `pip` externas).
- Modelo padrão: `translategemma:12b` (~8,1 GB).
- GPU com 16 GB de VRAM é recomendada (100% GPU em RTX 4080 SUPER 16 GB). Com menos VRAM, o Ollama pode usar CPU/RAM e ficar mais lento.

## Instalação automática (Windows)

Na raiz do repositório:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\setup_ollama.ps1
```

Ou dê dois cliques em `scripts\setup_ollama.cmd`.

O script:

1. detecta o `ollama.exe` no PATH ou em `%LOCALAPPDATA%\Programs\Ollama`;
2. se faltar, instala via `winget install Ollama.Ollama`; sem winget, baixa o instalador oficial `OllamaSetup.exe` e executa em modo silencioso;
3. sobe `ollama serve` em segundo plano se o servidor `http://127.0.0.1:11434` não estiver respondendo;
4. baixa o modelo (`ollama pull translategemma:12b`);
5. opcionalmente faz um teste rápido de geração.

Opções úteis:

```powershell
# apenas verificar (sem instalar/iniciar/baixar)
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\setup_ollama.ps1 -CheckOnly

# usar outro modelo
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\setup_ollama.ps1 -Model outro:modelo

# não baixar o modelo / não iniciar servidor
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\setup_ollama.ps1 -SkipPull -NoStart
```

## Instalação manual (Windows)

1. Baixe o instalador em https://ollama.com/download/windows e instale.
2. Abra o app do Ollama (ou rode `ollama serve` em um terminal).
3. Baixe o modelo:

```powershell
ollama pull translategemma:12b
ollama list
```

4. Teste:

```powershell
ollama run translategemma:12b "Responda apenas: OK"
```

## Verificar se o servidor está ativo

```powershell
Invoke-RestMethod http://127.0.0.1:11434/api/tags
ollama ps
```

O pipeline usa `OLLAMA_URL_PADRAO = "http://127.0.0.1:11434/api/chat"` em `pipeline/config.py`. Se você usa outro host/porta (`OLLAMA_HOST`), ajuste essa URL.

## Usar no pipeline

```powershell
$env:SHANTAE_LOCALE = "pt-BR"
python -m pipeline.traduzir_completo --modelo translategemma:12b
```

- O comando é retomável: unidades já traduzidas e sem alteração de override não chamam o modelo.
- Se o Ollama não estiver rodando, o comando falha com erro fatal; inicie o servidor e rode de novo (o que já foi salvo é mantido).
- Para descarregar o modelo da VRAM depois:

```powershell
ollama stop translategemma:12b
```

## Problemas comuns

- **`ollama` não reconhecido**: feche e reabra o terminal depois da instalação; o PATH é atualizado no login. O script tenta atualizar o PATH da sessão.
- **Servidor não responde**: abra o app do Ollama ou rode `ollama serve`; verifique se a porta 11434 não está em uso.
- **Modelo não encontrado**: rode `ollama pull translategemma:12b` (ou `scripts\setup_ollama.ps1 -CheckOnly` para diagnosticar).
- **Lentidão / falta de memória**: modelo de 12B pode usar CPU/RAM; feche outros programas ou use um modelo menor. O pipeline aceita `--modelo <nome>`.
- **Instalação silenciosa falhou**: use o instalador gráfico oficial; depois rode `scripts\setup_ollama.ps1 -NoInstall` para baixar o modelo e verificar.
