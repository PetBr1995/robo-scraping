# Monitor de Editais UFAM

[![CI](https://github.com/PetBr1995/robo-scraping/actions/workflows/ci.yml/badge.svg)](https://github.com/PetBr1995/robo-scraping/actions/workflows/ci.yml)
[![Monitor](https://github.com/PetBr1995/robo-scraping/actions/workflows/monitor.yml/badge.svg)](https://github.com/PetBr1995/robo-scraping/actions/workflows/monitor.yml)
![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

Robô em Python que monitora diariamente **6 portais da UFAM** (PROPESP Lato/Stricto Sensu, IComp, PPGI, IARTES e CONNOR), aplica filtragem inteligente em duas camadas e envia alertas de novos editais e chamadas no Telegram via GitHub Actions.

> Python bot that watches 6 university (UFAM) portals daily for new calls and postgraduate notices, filters relevant computing calls, and sends Telegram alerts on a GitHub Actions schedule.

![Preview dos alertas no Telegram](robo-ufam-preview.gif)

## Arquitetura

```mermaid
flowchart LR
    Cron["GitHub Actions\n10:00 diário (Manaus)"] --> Scraper["monitor_ufam.py\nRequests + BeautifulSoup"]
    Scraper --> Filter["Filtro em 2 camadas\n(Seleção + Área TI na PROPESP)"]
    Filter --> Diff{"Diff com\neditais_vistos.json"}
    Diff -->|Novos editais| Alert["Alerta no Telegram\n+ Commit estado"]
    Diff -->|Sem novidades| Heartbeat["Aviso diário\nVerificação concluída"]
    Scraper -.->|Timeout / Erro| Warn["formatar_falhas()\n+ ::warning:: no Actions"]
```

## Decisões de engenharia e resiliência

- **Zero infraestrutura (custo zero):** os links já processados ficam em `editais_vistos.json` ordenados alfabeticamente para manter diffs limpos no Git, atualizados automaticamente pelo `github-actions[bot]`.
- **Filtragem inteligente em 2 camadas:** normaliza texto sem acentos (`unicodedata.normalize`) para combinar termos de seleção (`edital`, `processo seletivo`, `aluno especial`, etc.) e, nos portais genéricos da PROPESP, exige também termos da área de Computação/TI.
- **Tolerância a falhas parciais e quirks acadêmicos:** trata fallback de encoding (`iso-8859-1` → UTF-8) e certificados SSL instáveis de portais universitários; se um portal falhar, os demais seguem normalmente e as falhas são reportadas no Telegram e no Actions (`::warning::`).
- **Heartbeat diário:** envia confirmação mesmo quando não há novos editais, garantindo visibilidade de que o monitor segue operando.
- **Testes automatizados offline:** suíte `pytest` com fixtures HTML e mock de rede rodando no CI a cada push/PR.

## Fork em 3 minutos

1. Faça um **Fork** deste repositório.
2. Em **Settings → Secrets and variables → Actions**, cadastre os secrets abaixo:

| Secret | Descrição | Obrigatório |
| --- | --- | --- |
| `TELEGRAM_TOKEN` | Token gerado pelo `@BotFather` | Sim |
| `TELEGRAM_CHAT_ID` | ID do chat ou canal que receberá os alertas | Sim |

3. Ative os workflows na aba **Actions** (o agendamento roda diariamente às **10:00**, horário de Manaus, ou manualmente via `workflow_dispatch`).

## Como rodar localmente

```bash
pip install -r requirements.txt
TELEGRAM_TOKEN=seu_token TELEGRAM_CHAT_ID=seu_chat python monitor_ufam.py
```

Para executar os testes unitários:

```bash
pip install pytest
python -m pytest -v
```
