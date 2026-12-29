"""Histórico de SOC pelo Compras.gov.br: cliente educado, busca confirmada pelo detector e gravação."""
import json
from datetime import date

import pytest
import requests

from radar.compras import ClienteCompras, buscar_soc, janelas, numero_controle, partes_controle
from radar.pipeline import run_soc_historico

from test_store_pipeline import CONFIG, FakeClient, TI_COMPRA


class Resp:
    def __init__(self, status=200, dados=None, ctype="application/json"):
        self.status_code = status
        self._dados = dados or {}
        self.headers = {"content-type": ctype}

    def json(self):
        return self._dados


class Sessao:
    """Responde por termo de busca; registra as chamadas."""

    def __init__(self, por_termo=None, erro=None, status=200, ctype="application/json"):
        self.por_termo = por_termo or {}
        self.erro, self.status, self.ctype = erro, status, ctype
        self.chamadas = []

    def get(self, url, params=None, timeout=None, headers=None):
        self.chamadas.append((url, dict(params), headers))
        if self.erro:
            raise self.erro
        regs = self.por_termo.get(params["objetoCompra"], [])
        return Resp(self.status, {"resultado": regs, "totalRegistros": len(regs), "totalPaginas": 1,
                                  "paginasRestantes": 0}, self.ctype)


def cliente(sessao):
    pausas = []
    c = ClienteCompras(session=sessao, sleep=pausas.append, agora=lambda: 0.0)
    return c, pausas


SOC = {"numeroControlePNCP": "00394460000141-1-000777/2025",
       "objetoCompra": "Contratação de serviços de Centro de Operações de Segurança (SOC) 24x7 com SIEM"}
NAO_SOC = {"numeroControlePNCP": "00394460000141-1-000778/2025",
           "objetoCompra": "Serviço de vigilância patrimonial e monitoramento de segurança de prédios"}


def test_janelas_cobrem_o_periodo_sem_sobrepor():
    js = janelas(date(2026, 12, 29), meses=12)
    assert js[0][1] == date(2026, 12, 29)
    assert all(i <= f and (f - i).days < 92 for i, f in js)
    assert all(js[k + 1][1] < js[k][0] for k in range(len(js) - 1))
    assert js[-1][0] <= date(2026, 1, 1)


def test_numero_controle_e_partes():
    assert numero_controle(SOC) == "00394460000141-1-000777/2025"
    assert numero_controle({"numeroControlePNCP": "lixo"}) is None
    assert partes_controle("00394460000141-1-000777/2025") == ("00394460000141", 2025, 777)


def test_busca_confirma_com_o_detector_e_respeita_a_pausa():
    s = Sessao({"SIEM": [SOC, NAO_SOC], "monitoramento de segurança": [NAO_SOC, SOC]})
    c, pausas = cliente(s)
    res = buscar_soc(c, [6], [(date(2025, 10, 1), date(2025, 12, 31))], termos=["SIEM", "monitoramento de segurança"])
    assert list(res.candidatos) == ["00394460000141-1-000777/2025"]
    assert res.descartados == 2 and res.interrompido is None
    assert c.chamadas == 2 and pausas == [2.5]          # 1 chamada a cada pausa_s
    url, params, headers = s.chamadas[0]
    assert url.endswith("/modulo-contratacoes/1_consultarContratacoes_PNCP_14133")
    assert params["codigoModalidade"] == 6 and params["dataPublicacaoPncpInicial"] == "2025-10-01"
    assert headers["User-Agent"].startswith("RadarTLS-research/")


@pytest.mark.parametrize("sessao", [
    Sessao(status=403), Sessao(status=429),
    Sessao(erro=requests.exceptions.ConnectionError("Connection reset by peer")),
    Sessao(ctype="text/html"),
])
def test_bloqueio_para_a_carga_sem_contornar(sessao):
    c, _ = cliente(sessao)
    res = buscar_soc(c, [6, 8], [(date(2025, 10, 1), date(2025, 12, 31))], termos=["SIEM", "ETIR"])
    assert res.interrompido and not res.candidatos
    assert len(sessao.chamadas) == 1                    # parou na primeira recusa


def test_informacao_complementar_conta_e_excluida_fica_de_fora():
    info = {"numeroControlePNCP": "00394460000141-1-000779/2025", "objetoCompra": "Serviços de segurança da informação",
            "informacaoComplementar": "Inclui SIEM e resposta a incidentes cibernéticos 24x7"}
    excluida = dict(SOC, numeroControlePNCP="00394460000141-1-000780/2025", contratacaoExcluida=True)
    c, _ = cliente(Sessao({"SIEM": [info, excluida]}))
    res = buscar_soc(c, [6], [(date(2025, 10, 1), date(2025, 12, 31))], termos=["SIEM"])
    assert list(res.candidatos) == ["00394460000141-1-000779/2025"] and res.excluidas == 1


def test_limite_de_chamadas():
    c, _ = cliente(Sessao())
    res = buscar_soc(c, [6], [(date(2025, 10, 1), date(2025, 12, 31))], termos=["a", "b", "c"], max_chamadas=2)
    assert c.chamadas == 2 and "limite" in res.interrompido


class PncpSOC(FakeClient):
    def compra_detalhe(self, cnpj, ano, seq):
        return dict(TI_COMPRA, numeroControlePNCP=f"{cnpj}-1-{seq:06d}/{ano}", sequencialCompra=seq, anoCompra=ano,
                    objetoCompra=SOC["objetoCompra"], dataEncerramentoProposta="2025-11-30T18:00:00")


def test_sem_gravar_so_conta_e_nao_toca_na_base(tmp_path):
    c, _ = cliente(Sessao({"SIEM": [SOC]}))
    rel = run_soc_historico(tmp_path, CONFIG, meses=1, cliente=c, hoje=date(2026, 12, 29))
    assert rel["confirmados_soc"] == 1 and rel["novos"] == 1 and "gravados" not in rel
    assert not (tmp_path / "items.json").exists()


def test_gravar_traz_o_registro_oficial_e_a_base_publica_nao_leva_a_marca(tmp_path):
    c, _ = cliente(Sessao({"SIEM": [SOC]}))
    rel = run_soc_historico(tmp_path, CONFIG, meses=1, cliente=c, hoje=date(2026, 12, 29), gravar=True,
                            pncp=PncpSOC())
    assert rel["gravados"] == 1 and rel["falhas_pncp"] == 0
    items = json.loads((tmp_path / "items.json").read_text())["items"]
    assert [i["id"] for i in items] == ["00394460000141-1-000777/2025"]
    assert "classificacao" not in items[0]               # a marca SOC é privada
    # segunda rodada: já na base, nada novo
    c2, _ = cliente(Sessao({"SIEM": [SOC]}))
    rel2 = run_soc_historico(tmp_path, CONFIG, meses=1, cliente=c2, hoje=date(2026, 12, 29), gravar=True,
                             pncp=PncpSOC())
    assert rel2["ja_na_base"] == 1 and rel2["novos"] == 0
