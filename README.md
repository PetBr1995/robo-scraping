# Monitor de editais UFAM

Robô em Python que acompanha portais da UFAM (PROPESP, IComp, PPGI, IARTES e CONNOR), filtra editais e chamadas e avisa no Telegram quando surge um link novo.

> Python bot that watches university (UFAM) portals for new calls for applications and sends Telegram alerts, scheduled with GitHub Actions.

## Como funciona
- Roda uma vez por dia pelo GitHub Actions (10:00 em Manaus)
- Filtra os links por termos de seleção e, na PROPESP, também pela área de computação
- Guarda os links já vistos em `editais_vistos.json` para não repetir alertas

## Stack
Python · Requests · BeautifulSoup · Telegram Bot API · GitHub Actions

## Como rodar
```bash
pip install -r requirements.txt
TELEGRAM_TOKEN=seu_token TELEGRAM_CHAT_ID=seu_chat python monitor_ufam.py
```
