"""Filtro SOC no pipeline: coleta (pré-filtro), classificação, exportação e CRM. Base de ofertas SINTÉTICA."""
import json

from radar.pipeline import Runner, classificar_registro, export_site
from radar.store import Store
from radar.supa import candidatos_crm

from test_store_pipeline import CONFIG, FakeClient, TI_COMPRA, make_runner
from test_normalize import REAL_COMPRA

SOC_COMPRA = dict(TI_COMPRA, numeroControlePNCP="00394460000141-1-000777/2026", sequencialCompra=777,
                  objetoCompra="Contratação de serviços de segurança cibernética por meio de Centro de Operações de "
                               "Segurança (SOC) com SIEM, em regime 24x7",
                  valorTotalEstimado=2_000_000.0)
SOC_ID = "00394460000141-1-000777/2026"
TLS_ID = "00394460000141-1-000123/2026"


class ClienteSoc(FakeClient):
    """Itens do edital de SOC não citam nenhuma oferta TLS (o registro continua só-SOC)."""

    def compra_itens(self, *a, **k):
        if 777 not in a and "777" not in map(str, a):          # edital TLS: itens da fixture base
            return super().compra_itens(*a, **k)
        return [{"numeroItem": 1, "descricao": "Serviço mensal de operação de SOC com SIEM", "quantidade": 12,
                 "valorTotal": 100.0, "orcamentoSigiloso": False}]


def _coleta(tmp_path, compras):
    make_runner(tmp_path, ClienteSoc(compras=compras)).run()
    return json.loads((tmp_path / "items.json").read_text())["items"]


def test_prefiltro_aceita_texto_de_soc_sem_termo_da_base(tmp_path):
    r = Runner(tmp_path, CONFIG, budget_min=1, backfill=False)
    assert not r._prefilter.search("centro de operacoes de seguranca")     # a base sintética não cita SOC...
    assert r.relevant_text("Centro de Operações de Segurança (SOC) 24x7")  # ...mas o detector aceita
    assert not r.relevant_text("Aquisição de cadeiras de escritório")


def test_registro_de_soc_e_coletado_e_a_marca_nao_vai_para_a_branch_data(tmp_path):
    items = _coleta(tmp_path, [REAL_COMPRA, SOC_COMPRA])
    assert [i["id"] for i in items] == [SOC_ID]
    bruto = (tmp_path / "items.json").read_text()
    it = items[0]
    assert "classificacao" not in it and not it.get("publicado_em")        # sem marca TLS nem SOC no dado público
    assert not any(k.startswith("soc") for k in it)
    assert "soc_termos" not in bruto and "so_soc" not in bruto
    assert it["itens"][0]["descricao"].startswith("Serviço mensal de operação de SOC")


def test_export_marca_soc_so_na_classificacao_e_separa_o_que_e_so_soc(tmp_path):
    _coleta(tmp_path, [TI_COMPRA, SOC_COMPRA])
    out = tmp_path / "site"
    n = export_site(tmp_path, out, CONFIG)
    assert n["oportunidades"] == 2
    por_id = {i["id"]: i["classificacao"] for i in json.loads((out / "opportunities.json").read_text())["items"]}
    soc, tls = por_id[SOC_ID], por_id[TLS_ID]
    assert soc["soc"] and soc["so_soc"] and not soc["tls"] and soc["score"] is None
    assert "Centro de operações de segurança" in soc["soc_termos"] and "SIEM" in soc["soc_termos"]
    assert "SOC" in soc["soc_trecho"] or "Segurança" in soc["soc_trecho"]
    assert tls["tls"] and not tls["soc"] and not tls["so_soc"] and "soc_termos" not in tls
    meta = json.loads((out / "meta.json").read_text())["publicado"]
    assert meta["so_soc"] == 1 and "SOC" in meta["criterio"]


def test_registro_tls_que_tambem_e_soc_nao_vira_so_soc(tmp_path):
    ambos = dict(TI_COMPRA, numeroControlePNCP="00394460000141-1-000888/2026", sequencialCompra=888,
                 objetoCompra="Suporte Cisco com Centro de Operações de Segurança (SOC) e SIEM 24x7")
    make_runner(tmp_path, FakeClient(compras=[ambos])).run()
    out = tmp_path / "site"
    export_site(tmp_path, out, CONFIG)
    c = json.loads((out / "opportunities.json").read_text())["items"][0]["classificacao"]
    assert c["tls"] and c["soc"] and not c["so_soc"]
    assert json.loads((out / "meta.json").read_text())["publicado"]["so_soc"] == 0


def test_registro_sem_tls_nem_soc_continua_fora(tmp_path):
    make_runner(tmp_path, ClienteSoc(compras=[REAL_COMPRA])).run()
    assert export_site(tmp_path, tmp_path / "site", CONFIG) == {"oportunidades": 0, "atas": 0}


def test_so_soc_respeita_o_vencimento(tmp_path):
    _coleta(tmp_path, [SOC_COMPRA])
    s = Store(tmp_path).load()
    s.items[SOC_ID]["data_encerramento_proposta"] = "2020-01-01T10:00"
    s.save("t")
    assert export_site(tmp_path, tmp_path / "site", CONFIG)["oportunidades"] == 0


def test_classificar_registro_traz_a_marca_para_pca_e_ata():
    from radar.ofertas import BaseOfertas
    from conftest import FIXTURE_OFERTAS
    base = BaseOfertas.load(FIXTURE_OFERTAS)
    pca = {"tipo": "pca", "objeto": "Serviço de SOC", "info_complementar": "Monitoramento de incidentes de segurança 24x7"}
    c = classificar_registro(base, pca)
    assert c["soc"] and c["soc_termos"] and not c["tls"]
    ata = {"tipo": "ata", "objeto": "Registro de preços de material de escritório",
           "compra": {"objeto": "Contratação de serviços de MSSP e SIEM"}}
    assert classificar_registro(base, ata)["soc"]       # texto da contratação de origem conta
    assert not classificar_registro(base, {"tipo": "pca", "objeto": "Cadeira giratória"})["soc"]


def test_so_soc_nunca_vai_para_o_crm_automatico():
    terr = {"bsb": "Vendedor A"}
    items = [{"id": "a", "classificacao": {"score": 90, "territorio": terr, "so_soc": True}},
             {"id": "b", "classificacao": {"score": 90, "territorio": terr, "soc": True, "so_soc": False}},
             {"id": "c", "classificacao": {"score": None, "territorio": terr, "so_soc": True}}]
    assert [x["item_id"] for x in candidatos_crm(items, 80)] == ["b"]


# ---------- as 3 portas de coleta (ata, contrato, PCA): registro só-SOC entra; sem SOC nem TLS continua fora ----------
# Cada teste falha se a porta voltar a exigir só a oferta TLS (`_interessa` sem o SOC).

ATA_SOC = {"numeroControlePNCPAta": "00394460000141-1-000321/2026-000001", "numeroAtaRegistroPreco": "SOC-01", "anoAta": 2026,
           "numeroControlePNCPCompra": "00394460000141-1-000321/2026", "cancelado": False,
           "dataAssinatura": "2026-03-01", "vigenciaInicio": "2026-03-01", "vigenciaFim": "2027-03-01",
           "dataPublicacaoPncp": "2026-03-02", "cnpjOrgao": "00394460000141", "nomeOrgao": "ORGAO SINTETICO",
           "codigoUnidadeOrgao": "1", "nomeUnidadeOrgao": "Unidade sintética",
           "objetoContratacao": "Registro de preços de serviços de Centro de Operações de Segurança (SOC) com SIEM"}
ATA_FORA = dict(ATA_SOC, numeroControlePNCPAta="00394460000141-1-000322/2026-000001",
                numeroControlePNCPCompra="00394460000141-1-000322/2026",
                objetoContratacao="Registro de preços de cadeiras de escritório")

CONTRATO_SOC = {"numeroControlePNCP": "00394460000141-2-000411/2026", "numeroContratoEmpenho": "11/2026", "processo": "1/2026",
                "dataAssinatura": "2026-03-01", "dataVigenciaInicio": "2026-03-01", "dataVigenciaFim": "2027-03-01",
                "dataPublicacaoPncp": "2026-03-02", "valorGlobal": 500000.0, "niFornecedor": "00000000000191",
                "nomeRazaoSocialFornecedor": "FORNECEDOR SINTETICO", "orgaoEntidade": {"razaoSocial": "ORGAO SINTETICO"},
                "unidadeOrgao": {"ufSigla": "DF", "nomeUnidade": "Unidade sintética"},
                "objetoContrato": "Contratação de serviço gerenciado de SOC com monitoramento de incidentes de segurança 24x7"}
CONTRATO_FORA = dict(CONTRATO_SOC, numeroControlePNCP="00394460000141-2-000412/2026",
                     objetoContrato="Contratação de serviço de limpeza predial")

PCA_SOC = {"idPcaPncp": "PCA-SINT-1", "anoPca": 2026, "orgaoEntidadeCnpj": "00394460000141", "codigoUnidade": "1",
           "itens": [{"numeroItem": 1, "descricaoItem": "Serviço de SOC com SIEM e monitoramento de incidentes de segurança 24x7"},
                     {"numeroItem": 2, "descricaoItem": "Cadeira giratória"}]}


def _runner(tmp_path):
    return Runner(tmp_path, CONFIG, budget_min=1, backfill=False)


def test_porta_da_ata_aceita_so_soc_e_recusa_o_resto(tmp_path):
    r = _runner(tmp_path)
    r.ingest_ata(ATA_FORA)
    assert not r.store.atas
    r.ingest_ata(ATA_SOC)
    assert list(r.store.atas) == [ATA_SOC["numeroControlePNCPAta"]]
    c = r.store.atas[ATA_SOC["numeroControlePNCPAta"]]["classificacao"]
    assert c["soc"] and not c["tls"]


def test_porta_do_contrato_aceita_so_soc_e_recusa_o_resto(tmp_path):
    r = _runner(tmp_path)
    r.ingest_contrato(CONTRATO_FORA)
    assert not r.store.items
    r.ingest_contrato(CONTRATO_SOC)
    assert list(r.store.items) == [CONTRATO_SOC["numeroControlePNCP"]]
    c = r.store.items[CONTRATO_SOC["numeroControlePNCP"]]["classificacao"]
    assert c["soc"] and not c["tls"]


def test_porta_do_pca_aceita_so_o_item_de_soc(tmp_path):
    r = _runner(tmp_path)
    r.ingest_pca(PCA_SOC, {2026})
    assert len(r.store.items) == 1                                   # o item de cadeira fica de fora
    it = next(iter(r.store.items.values()))
    assert it["tipo"] == "pca" and it["classificacao"]["soc"] and not it["classificacao"]["tls"]

