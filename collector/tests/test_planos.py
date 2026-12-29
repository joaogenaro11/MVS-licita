"""Coleta dos planos de TI (PR 2), com HTTP falso: nenhuma requisição real, nenhum órgão real."""
from pathlib import Path

import requests
import yaml

from radar.planos import (Educado, coletar, escolher_vigentes, links_de_planos, resumo_markdown, tipo_do_plano,
                          vigencia_do_texto)

ROOT = Path(__file__).resolve().parents[2]
RX = "pdti|pdtic|ptic|peti|petic|pdtis|pedtic|plano[ _-]?diretor|plano[ _-]?estrat[eé]gico[ _-]?de[ _-]?t"

INDICE = """<html><body>
<a href="/arquivos/pdti-2021-2024.pdf">PDTI 2021-2024</a>
<a href="/arquivos/pdtic_2025_2027.pdf">Plano Diretor de Tecnologia da Informação e Comunicação</a>
<a href="https://x.gov.br/arquivos/PETIC%202023%20a%202026.pdf">PETIC</a>
<a href="/noticias/pdtic-aprovado">Notícia: PDTIC aprovado</a>
<a href="/arquivos/relatorio-anual-2025.pdf">Relatório anual</a>
<a href="mailto:ti@x.gov.br">contato</a>
</body></html>"""


class Resp:
    def __init__(self, status=200, text="", ctype="text/html", url=None):
        self.status_code, self.text, self.headers, self.url = status, text, {"content-type": ctype}, url

    def close(self):
        pass

    def iter_content(self, n):
        dados = self.text.encode() if isinstance(self.text, str) else self.text
        for i in range(0, len(dados), n):
            yield dados[i:i + n]


class Sessao:
    """Responde por URL; registra a ordem das chamadas e o User-Agent."""
    def __init__(self, rotas):
        self.rotas, self.chamadas = rotas, []

    def get(self, url, headers=None, timeout=None, allow_redirects=True, stream=False):
        self.chamadas.append((url, headers.get("User-Agent")))
        r = self.rotas.get(url, Resp(404))
        if isinstance(r, Exception):
            raise r
        if r.url is None:
            r.url = url
        return r


def _http(rotas, pausas=None):
    t = [0.0]
    pausas = pausas if pausas is not None else []
    return Educado(user_agent="RadarTLS-teste/1.0", pausa_s=4, session=Sessao(rotas),
                   sleep=lambda s: (pausas.append(s), t.__setitem__(0, t[0] + s)), agora=lambda: t[0])


def test_tipo_e_vigencia_pelo_nome():
    assert tipo_do_plano("PETIC 2023 a 2026") == "PETI"
    assert tipo_do_plano("plano_diretor_de_tecnologia_da_informacao_e_comunicacao_pdtic_2023_2025.pdf") == "PDTIC"
    assert tipo_do_plano("PDTIS 2024-2028") == "PDTI"
    assert tipo_do_plano("PEDTIC PRODERJ 2025.pdf") == "PDTIC"
    assert tipo_do_plano("relatorio anual") is None
    assert vigencia_do_texto("pdti-2026-2028-exercicio-2026.pdf") == (2026, 2028)
    assert vigencia_do_texto("PETIC%202023%20a%202026") == (2023, 2026)
    assert vigencia_do_texto("PDTI_2023_2024") == (2023, 2024)
    assert vigencia_do_texto("ata 2026 2045") is None   # período implausível
    assert vigencia_do_texto("versão 3") is None


def test_links_da_pagina_indice_e_o_mais_recente_por_tipo():
    links = links_de_planos(INDICE, "https://x.gov.br/ti/planos", RX)
    assert [(l["tipo"], l["vigencia"], l["documento"]) for l in links] == [
        ("PDTI", (2021, 2024), True), ("PDTIC", (2025, 2027), True), ("PETI", (2023, 2026), True), ("PDTIC", None, False)]
    assert links[0]["url"] == "https://x.gov.br/arquivos/pdti-2021-2024.pdf"
    melhor = escolher_vigentes(links)
    assert melhor["PDTIC"]["url"].endswith("pdtic_2025_2027.pdf")   # a notícia (não é arquivo) não conta
    assert set(melhor) == {"PDTI", "PDTIC", "PETI"}


CFG = {"coleta": {"regex_links": RX}, "orgaos": [
    {"cnpj": "11111111000111", "nome": "Órgão Índice", "modo": "indice", "conf": "ok", "url": "https://x.gov.br/ti/planos"},
    {"cnpj": "22222222000122", "nome": "Órgão Doc", "modo": "documento", "conf": "ok", "url": "https://y.gov.br/a/PDTI-2026-2029.pdf"},
    {"cnpj": "33333333000133", "nome": "Órgão Sem", "modo": "sem_fonte", "nota": "sem plano público"},
    {"cnpj": "44444444000144", "nome": "Órgão Manual", "modo": "manual"},
    {"cnpj": "55555555000155", "nome": "Órgão Captcha", "modo": "indice", "conf": "ok", "url": "https://z.gov.br/ti"},
    {"cnpj": "66666666000166", "nome": "Órgão Mesmo Domínio", "modo": "indice", "conf": "ok", "url": "https://z.gov.br/outro"},
    {"cnpj": "77777777000177", "nome": "Órgão Robots", "modo": "indice", "conf": "ok", "url": "https://w.gov.br/privado/ti"},
    {"cnpj": "88888888000188", "nome": "Órgão Doc Sem Ano", "modo": "documento", "conf": "busca",
     "url": "https://v.gov.br/Plano_PDTIC_r03.pdf", "vigencia": [2026, 2027]},
]}
ROTAS = {
    "https://x.gov.br/robots.txt": Resp(404), "https://x.gov.br/ti/planos": Resp(200, INDICE),
    "https://y.gov.br/robots.txt": Resp(200, "User-agent: *\nDisallow:\n"), "https://y.gov.br/a/PDTI-2026-2029.pdf": Resp(200, "", "application/pdf"),
    "https://z.gov.br/robots.txt": Resp(404), "https://z.gov.br/ti": Resp(200, '<div class="g-recaptcha"></div>'),
    "https://w.gov.br/robots.txt": Resp(200, "User-agent: *\nDisallow: /privado/\n"),
    "https://v.gov.br/robots.txt": Resp(404), "https://v.gov.br/Plano_PDTIC_r03.pdf": Resp(200, "", "application/pdf"),
}


def _por(linhas):
    return {(l["orgao_cnpj"], l["tipo"]): l for l in linhas}


def test_coleta_modos_e_bloqueios():
    pausas = []
    http = _http(dict(ROTAS), pausas)
    linhas, rel = coletar(CFG, http, agora_iso="2026-12-28T12:00:00+00:00")
    p = _por(linhas)
    assert p[("11111111000111", "PDTIC")]["situacao"] == "encontrado"
    assert (p[("11111111000111", "PDTIC")]["vigencia_inicio"], p[("11111111000111", "PDTIC")]["vigencia_fim"]) == (2025, 2027)
    assert p[("11111111000111", "PDTIC")]["vigencia_fonte"] == "titulo"
    assert p[("11111111000111", "PDTI")]["vigencia_fim"] == 2024       # vencido é calculado depois (analise.py)
    d = p[("22222222000122", "PDTI")]
    assert d["situacao"] == "encontrado" and d["url_oficial"].endswith("PDTI-2026-2029.pdf") and d["vigencia_fim"] == 2029
    assert p[("22222222000122", "PETI")]["situacao"] == "nao_localizado"
    assert all(p[("33333333000133", t)]["situacao"] == "nao_localizado" for t in ("PDTI", "PDTIC", "PETI"))
    assert not any(k[0] == "44444444000144" for k in p)                 # manual: não mexe
    assert p[("55555555000155", "PDTI")]["situacao"] == "bloqueado" and p[("55555555000155", "PDTI")]["observacao"].startswith("captcha (marcador 'g-recaptcha'")
    assert p[("66666666000166", "PDTI")]["situacao"] == "bloqueado"     # mesmo domínio: nem tenta de novo
    assert "https://z.gov.br/outro" not in [u for u, _ in http.session.chamadas]
    assert p[("77777777000177", "PETI")]["observacao"] == "robots.txt não permite"
    assert "https://w.gov.br/privado/ti" not in [u for u, _ in http.session.chamadas]
    sem_ano = p[("88888888000188", "PDTIC")]
    assert (sem_ano["vigencia_inicio"], sem_ano["vigencia_fim"], sem_ano["vigencia_fonte"]) == (2026, 2027, "manual")
    assert all(ua == "RadarTLS-teste/1.0" for _, ua in http.session.chamadas)
    assert len(rel) == 8 and "Órgão Captcha" in resumo_markdown(rel)


def test_captcha_embutido_em_pagina_completa_nao_bloqueia():
    pagina = INDICE.replace("</body>", '<form><div class="h-captcha"></div></form>' +
                            "".join(f'<a href="/p{i}">item {i}</a>' for i in range(12)) + "</body>")
    cfg = {"coleta": {"regex_links": RX}, "orgaos": [
        {"cnpj": "11111111000111", "nome": "Página com widget", "modo": "indice", "conf": "ok", "url": "https://x.gov.br/ti"},
        {"cnpj": "22222222000122", "nome": "Mesmo domínio", "modo": "documento", "conf": "ok",
         "url": "https://x.gov.br/a/PDTI-2026-2029.pdf"}]}
    rotas = {"https://x.gov.br/robots.txt": Resp(404), "https://x.gov.br/ti": Resp(200, pagina),
             "https://x.gov.br/a/PDTI-2026-2029.pdf": Resp(200, "", "application/pdf")}
    linhas, rel = coletar(cfg, _http(rotas), agora_iso="t")
    p = _por(linhas)
    assert p[("11111111000111", "PDTIC")]["situacao"] == "encontrado"
    assert p[("22222222000122", "PDTI")]["situacao"] == "encontrado"      # o domínio não foi parado
    assert rel[0]["aviso"].startswith("captcha embutido ignorado: página completa (marcador 'captcha'")
    assert "captcha embutido ignorado" in resumo_markdown(rel)


def test_link_de_documento_que_devolve_html_nao_e_encontrado():
    cfg = {"coleta": {"regex_links": RX}, "orgaos": [
        {"cnpj": "11111111000111", "nome": "Devolve página", "modo": "documento", "conf": "ok",
         "url": "https://x.gov.br/arq/pdtic_2026_2028.pdf"},
        {"cnpj": "22222222000122", "nome": "Devolve desafio", "modo": "documento", "conf": "ok",
         "url": "https://y.gov.br/arq/pdti_2026_2028.pdf"}]}
    pagina = "<!doctype html><html><head><title>Portal gov.br</title></head><body>" + \
             "".join(f'<a href="/p{i}">item</a>' for i in range(30)) + "</body></html>"
    rotas = {"https://x.gov.br/robots.txt": Resp(404), "https://x.gov.br/arq/pdtic_2026_2028.pdf": Resp(200, pagina),
             "https://y.gov.br/robots.txt": Resp(404),
             "https://y.gov.br/arq/pdti_2026_2028.pdf": Resp(200, '<html><div class="g-recaptcha"></div></html>')}
    linhas, rel = coletar(cfg, _http(rotas), agora_iso="t")
    p = _por(linhas)
    assert not any(k[0] == "11111111000111" for k in p)
    assert rel[0]["resultado"].startswith("não é documento: o link devolveu uma página HTML") and "Portal gov.br" in rel[0]["resultado"]
    assert p[("22222222000122", "PDTI")]["situacao"] == "bloqueado"


def test_pausa_por_dominio():
    pausas = []
    http = _http({"https://x.gov.br/robots.txt": Resp(404), "https://x.gov.br/a": Resp(200, "ok"), "https://x.gov.br/b": Resp(200, "ok")}, pausas)
    http.buscar("https://x.gov.br/a")
    http.buscar("https://x.gov.br/b")
    assert pausas == [4, 4]   # robots -> a -> b, sempre 4 s entre requisições ao mesmo domínio


def test_http_403_e_conexao_derrubada_bloqueiam_e_timeout_nao_grava():
    cfg = {"coleta": {"regex_links": RX}, "orgaos": [
        {"cnpj": "11111111000111", "nome": "A", "modo": "indice", "url": "https://a.gov.br/ti"},
        {"cnpj": "22222222000122", "nome": "B", "modo": "indice", "url": "https://b.gov.br/ti"},
        {"cnpj": "33333333000133", "nome": "C", "modo": "indice", "url": "https://c.gov.br/ti"}]}
    rotas = {"https://a.gov.br/robots.txt": Resp(404), "https://a.gov.br/ti": Resp(403),
             "https://b.gov.br/robots.txt": Resp(404),
             "https://b.gov.br/ti": requests.exceptions.ConnectionError("Connection reset by peer"),
             "https://c.gov.br/robots.txt": Resp(404), "https://c.gov.br/ti": requests.exceptions.ReadTimeout("lento")}
    linhas, rel = coletar(cfg, _http(rotas), agora_iso="t")
    p = _por(linhas)
    assert p[("11111111000111", "PDTI")]["observacao"] == "HTTP 403"
    assert p[("22222222000122", "PDTI")]["observacao"] == "conexão derrubada pelo servidor"
    assert not any(k[0] == "33333333000133" for k in p) and "erro temporário" in rel[2]["resultado"]


def test_para_gravar_url_nao_confirmada_nao_gera_linha():
    linhas, rel = coletar(CFG, _http(dict(ROTAS)), agora_iso="t", so_confirmadas=True)
    assert not any(l["orgao_cnpj"] == "88888888000188" for l in linhas)
    assert "não confirmada" in rel[-1]["nao_gravado"]


def test_config_real_dos_32_orgaos():
    cfg = yaml.safe_load((ROOT / "config" / "planos_ti.yml").read_text(encoding="utf-8"))
    orgaos = cfg["orgaos"]
    assert len(orgaos) == 32 and len({o["cnpj"] for o in orgaos}) == 32
    rel = yaml.safe_load((ROOT / "config" / "orgaos_relevantes.yml").read_text(encoding="utf-8"))["orgaos"][:32]
    assert {o["cnpj"] for o in orgaos} == {o["cnpj"] for o in rel}   # os 32 da pesquisa = grupo "Grande porte"
    for o in orgaos:
        assert o["modo"] in ("indice", "documento", "manual", "sem_fonte", "bloqueado")
        if o["modo"] in ("indice", "documento"):
            assert o["url"].startswith("https://") and o.get("conf") in ("ok", "busca", "falhou")


def test_baixar_respeita_limite_e_status():
    from radar.planos import DownloadError, baixar
    rotas = {"https://x.gov.br/robots.txt": Resp(404), "https://x.gov.br/a.pdf": Resp(200, "%PDF" + "x" * 2000, "application/pdf"),
             "https://x.gov.br/b.pdf": Resp(404)}
    http = _http(rotas)
    assert baixar(http, "https://x.gov.br/a.pdf", 1).startswith(b"%PDF")
    import pytest
    with pytest.raises(DownloadError, match="maior que"):
        baixar(http, "https://x.gov.br/a.pdf", 0.001)
    rotas["https://x.gov.br/c.pdf"] = Resp(200, "<!doctype html>", "text/html")
    with pytest.raises(DownloadError, match="não é documento"):
        baixar(http, "https://x.gov.br/c.pdf", 1)
    with pytest.raises(DownloadError, match="HTTP 404"):
        baixar(http, "https://x.gov.br/b.pdf", 1)
