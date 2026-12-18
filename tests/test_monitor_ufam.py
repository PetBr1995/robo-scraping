import sys
from pathlib import Path
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import monitor_ufam as mu


HTML_FIXTURE = """
<html>
  <body>
    <a href="/edital-ppgi-2026#secao">Edital de Seleção PPGI 2026</a>
    <a href="/sobre-departamento">Sobre o departamento</a>
    <a href="mailto:contato@ufam.edu.br">Edital por e-mail</a>
    <a href="#topo">Edital no topo</a>
  </body>
</html>
"""


def test_normalizar_texto_remove_acentos_e_espacos():
    assert mu.normalizar_texto("  Inscrição   Computação  ") == "inscricao computacao"


def test_link_relevante_filtra_por_tipo_portal():
    assert mu.link_relevante("Edital de Seleção em Computação", "https://propesp.ufam.edu.br/1", "propesp") is True
    assert mu.link_relevante("Edital de Seleção em Medicina", "https://propesp.ufam.edu.br/2", "propesp") is False
    assert mu.link_relevante("Edital de Seleção 2026", "https://icomp.ufam.edu.br/3", "especifico") is True
    assert mu.link_relevante("Calendário Acadêmico", "https://icomp.ufam.edu.br/4", "especifico") is False


def test_coletar_links_portal_com_fixture_html(monkeypatch):
    resp = MagicMock()
    resp.text = HTML_FIXTURE
    resp.encoding = "utf-8"
    resp.raise_for_status.return_value = None
    monkeypatch.setattr(mu.requests, "get", lambda *a, **kw: resp)

    portal = {"name": "IComp - UFAM", "url": "https://icomp.ufam.edu.br/", "type": "especifico"}
    falhas = []
    encontrados = mu.coletar_links_portal(portal, falhas)

    assert falhas == []
    assert list(encontrados.keys()) == ["https://icomp.ufam.edu.br/edital-ppgi-2026"]
    assert encontrados["https://icomp.ufam.edu.br/edital-ppgi-2026"]["fonte"] == "IComp - UFAM"


def test_coletar_links_portal_registra_falha_em_timeout(monkeypatch):
    def fake_get(*args, **kwargs):
        raise mu.requests.exceptions.Timeout("timeout simulado")

    monkeypatch.setattr(mu.requests, "get", fake_get)

    portal = {"name": "PPGI - UFAM", "url": "https://ppgi.ufam.edu.br/", "type": "especifico"}
    falhas = []
    encontrados = mu.coletar_links_portal(portal, falhas)

    assert encontrados == {}
    assert falhas == [portal]


def test_formatar_falhas_escapa_html():
    saida = mu.formatar_falhas([
        {"name": "IComp & <UFAM>", "url": "https://icomp.ufam.edu.br/?a=1&b=2"},
    ])
    assert "N\u00e3o consegui ler estas fontes" in saida
    assert "IComp &amp; &lt;UFAM&gt;" in saida
    assert "https://icomp.ufam.edu.br/?a=1&amp;b=2" in saida
