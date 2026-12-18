import html
import json
import logging
import os
import sys
import unicodedata
from pathlib import Path
from typing import Dict, List, Set
from urllib.parse import urljoin, urlparse

import requests
import urllib3
from bs4 import BeautifulSoup

# Desabilita avisos de certificado SSL não verificado (comum em portais acadêmicos)
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

STATE_FILE = Path("editais_vistos.json")
REQUEST_TIMEOUT = 25

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8",
}

MONITORED_URLS: List[Dict[str, str]] = [
    {
        "name": "PROPESP - Lato Sensu",
        "url": "https://propesp.ufam.edu.br/pos-graduacao-lato-sensu.html",
        "type": "propesp",
    },
    {
        "name": "PROPESP - Stricto Sensu",
        "url": "https://propesp.ufam.edu.br/pos-graduacao-stricto-sensu.html",
        "type": "propesp",
    },
    {
        "name": "IComp - UFAM",
        "url": "https://icomp.ufam.edu.br/",
        "type": "especifico",
    },
    {
        "name": "PPGI - UFAM",
        "url": "https://ppgi.ufam.edu.br/",
        "type": "especifico",
    },
    {
        "name": "IARTES - IComp",
        "url": "https://iartes.icomp.ufam.edu.br/",
        "type": "especifico",
    },
    {
        "name": "CONNOR - IComp",
        "url": "https://connor.icomp.ufam.edu.br/",
        "type": "especifico",
    },
]

TERMOS_SELECAO = [
    "edital",
    "seleção",
    "inscrição",
    "aluno especial",
    "processo seletivo",
    "chamada",
    "vagas",
    "turma",
    "residência",
    "resultado",
    "retificação",
]

TERMOS_AREA = [
    "informática",
    "computação",
    "ppgi",
    "iartes",
    "connor",
    "inteligência artificial",
    "cibersegurança",
    "testes de software",
    "icomp",
    "faepi",
]


def normalizar_texto(texto: str) -> str:
    """Remove acentos e converte para minúsculas para comparação robusta."""
    nfkd = unicodedata.normalize("NFKD", texto)
    sem_acentos = "".join(c for c in nfkd if not unicodedata.combining(c))
    return " ".join(sem_acentos.lower().split())


TERMOS_SELECAO_NORM = [normalizar_texto(t) for t in TERMOS_SELECAO]
TERMOS_AREA_NORM = [normalizar_texto(t) for t in TERMOS_AREA]


def contem_algum_termo(texto_norm: str, termos_norm: List[str]) -> bool:
    return any(termo in texto_norm for termo in termos_norm)


def link_relevante(texto: str, url: str, tipo_portal: str) -> bool:
    """Aplica a regra de filtragem inteligente conforme o tipo de domínio."""
    conteudo_norm = normalizar_texto(f"{texto} {url}")

    tem_selecao = contem_algum_termo(conteudo_norm, TERMOS_SELECAO_NORM)
    if not tem_selecao:
        return False

    if tipo_portal == "propesp":
        return contem_algum_termo(conteudo_norm, TERMOS_AREA_NORM)

    return True


def coletar_links_portal(portal: Dict[str, str], falhas: List[Dict[str, str]]) -> Dict[str, Dict[str, str]]:
    """Extrai links relevantes de um portal sem interromper o loop em caso de erro."""
    encontrados: Dict[str, Dict[str, str]] = {}
    url_base = portal["url"]
    nome_portal = portal["name"]
    tipo_portal = portal["type"]

    try:
        logger.info("Verificando %s (%s)...", nome_portal, url_base)
        resposta = requests.get(
            url_base,
            headers=HEADERS,
            timeout=REQUEST_TIMEOUT,
            verify=False,
        )
        resposta.raise_for_status()
        if not resposta.encoding or resposta.encoding.lower() == "iso-8859-1":
            resposta.encoding = resposta.apparent_encoding or "utf-8"
    except requests.exceptions.Timeout:
        logger.warning("Timeout ao acessar %s (%s). Pulando...", nome_portal, url_base)
        falhas.append(portal)
        return encontrados
    except requests.exceptions.RequestException as exc:
        logger.warning("Erro de rede ao acessar %s (%s): %s. Pulando...", nome_portal, url_base, exc)
        falhas.append(portal)
        return encontrados

    soup = BeautifulSoup(resposta.text, "html.parser")

    for anchor in soup.find_all("a", href=True):
        href = anchor["href"].strip()
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue

        url_absoluta = urljoin(url_base, href).split("#")[0].strip()
        parsed = urlparse(url_absoluta)
        if parsed.scheme not in ("http", "https"):
            continue

        texto_link = " ".join(anchor.get_text(" ", strip=True).split())
        if not texto_link:
            texto_link = anchor.get("title", "").strip() or url_absoluta

        if link_relevante(texto_link, url_absoluta, tipo_portal):
            if url_absoluta not in encontrados:
                encontrados[url_absoluta] = {
                    "titulo": texto_link,
                    "url": url_absoluta,
                    "fonte": nome_portal,
                }

    logger.info("Encontrados %d links relevantes em %s.", len(encontrados), nome_portal)
    return encontrados


def enviar_mensagem_telegram(token: str, chat_id: str, mensagem_html: str) -> bool:
    """Envia uma mensagem formatada em HTML via API de Bots do Telegram."""
    endpoint = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": mensagem_html,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }

    try:
        resp = requests.post(endpoint, json=payload, timeout=REQUEST_TIMEOUT)
        if not resp.ok:
            logger.error(
                "Falha ao enviar mensagem no Telegram (HTTP %s): %s",
                resp.status_code,
                resp.text,
            )
            return False
        return True
    except requests.exceptions.RequestException as exc:
        logger.error("Falha de rede ao enviar mensagem no Telegram: %s", exc)
        return False


def carregar_estado() -> Set[str]:
    """Carrega o conjunto de URLs já processadas do arquivo JSON."""
    if not STATE_FILE.exists():
        return set()
    try:
        dados = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        if isinstance(dados, list):
            return set(str(item) for item in dados)
    except (json.JSONDecodeError, OSError) as exc:
        logger.error("Erro ao ler %s: %s", STATE_FILE, exc)
    return set()


def salvar_estado(links_vistos: Set[str]) -> None:
    """Salva os links vistos ordenados alfabeticamente para manter diffs limpos no Git."""
    lista_ordenada = sorted(links_vistos)
    STATE_FILE.write_text(
        json.dumps(lista_ordenada, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    logger.info("Estado salvo em %s (%d links).", STATE_FILE, len(lista_ordenada))


def formatar_alerta(item: Dict[str, str]) -> str:
    fonte = html.escape(item["fonte"])
    titulo = html.escape(item["titulo"])
    url = html.escape(item["url"], quote=True)
    return (
        f"📢 <b>Novo Edital / Chamada UFAM</b>\n\n"
        f"🏛 <b>Fonte:</b> {fonte}\n"
        f"📄 <b>Título:</b> {titulo}\n"
        f"🔗 <a href=\"{url}\">Acessar link</a>"
    )


def formatar_falhas(falhas: List[Dict[str, str]]) -> str:
    """Lista as fontes que não puderam ser lidas, para conferência manual."""
    itens = "\n".join(
        f"• <a href=\"{html.escape(p['url'], quote=True)}\">{html.escape(p['name'])}</a>"
        for p in falhas
    )
    return f"⚠️ <b>Não consegui ler estas fontes. Confira manualmente:</b>\n{itens}"


def main() -> None:
    telegram_token = os.environ.get("TELEGRAM_TOKEN", "").strip()
    telegram_chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()

    if not telegram_token or not telegram_chat_id:
        logger.error("As variáveis de ambiente TELEGRAM_TOKEN e TELEGRAM_CHAT_ID são obrigatórias.")
        sys.exit(1)

    primeira_execucao = not STATE_FILE.exists()
    links_vistos = carregar_estado()

    links_atuais: Dict[str, Dict[str, str]] = {}
    falhas: List[Dict[str, str]] = []
    for portal in MONITORED_URLS:
        encontrados = coletar_links_portal(portal, falhas)
        for url, info in encontrados.items():
            links_atuais.setdefault(url, info)

    for portal in falhas:
        print(f"::warning::Fonte não lida: {portal['name']}")
    if len(falhas) == len(MONITORED_URLS):
        enviar_mensagem_telegram(telegram_token, telegram_chat_id, formatar_falhas(falhas))
        sys.exit(1)
    aviso = f"\n\n{formatar_falhas(falhas)}" if falhas else ""
    lidas = ", ".join(html.escape(p["name"]) for p in MONITORED_URLS if p not in falhas)

    if primeira_execucao:
        logger.info(
            "Primeira execução detectada. Indexando %d links sem disparar alertas individuais.",
            len(links_atuais),
        )
        mensagem_ativacao = (
            "✅ <b>Monitor UFAM ativado com sucesso!</b>\n\n"
            f"📌 <b>{len(links_atuais)}</b> links atuais foram indexados como base inicial "
            f"Fontes lidas: {lidas}.\n"
            "🔔 A partir de agora, você receberá alertas automáticos apenas para novos editais e chamadas."
            f"{aviso}"
        )
        if not enviar_mensagem_telegram(telegram_token, telegram_chat_id, mensagem_ativacao):
            logger.error("Não foi possível enviar a mensagem de ativação no Telegram. Abortando sem salvar estado.")
            sys.exit(1)
        salvar_estado(set(links_atuais.keys()))
        return

    novos_links = [
        info for url, info in sorted(links_atuais.items()) if url not in links_vistos
    ]

    if not novos_links:
        logger.info("Nenhum novo edital encontrado nesta execução.")
        mensagem_sem_novidades = (
            "✅ <b>Monitor UFAM — Verificação concluída</b>\n\n"
            f"Nenhum edital ou chamada nova hoje nas fontes lidas: {lidas}."
            f"{aviso}"
        )
        enviar_mensagem_telegram(telegram_token, telegram_chat_id, mensagem_sem_novidades)
        return

    logger.info("Encontrados %d novos links. Enviando alertas no Telegram...", len(novos_links))
    for item in novos_links:
        mensagem = formatar_alerta(item)
        if enviar_mensagem_telegram(telegram_token, telegram_chat_id, mensagem):
            links_vistos.add(item["url"])

    if falhas:
        enviar_mensagem_telegram(telegram_token, telegram_chat_id, formatar_falhas(falhas))

    salvar_estado(links_vistos)


if __name__ == "__main__":
    main()
