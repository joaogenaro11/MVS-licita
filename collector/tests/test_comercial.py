"""Atestados (atende / próximo) e territórios por vendedor — com bases SINTÉTICAS.

As bases reais são privadas (Supabase, tabela radar_bases). Os testes com elas só verificam a
estrutura e casos neutros, para não expor o conteúdo no log público do CI.
"""
import os

import pytest

from radar.comercial import BaseAtestados, BaseTerritorios, chave
from radar.pipeline import aplicar_comercial

SERV = ["manutenção", "suporte técnico", "assistência técnica"]
ATESTADOS = {
    "versao": "teste",
    "atestados": [
        {"id": "otico", "titulo": "Exemplo — transporte óptico", "tipo": "Atestado", "emissor": "Cliente A", "titular": "Empresa",
         "atende": [[["DWDM", "transporte óptico"]]],
         "proximo": [[["rede óptica", "CWDM"]]]},
        {"id": "servidores", "titulo": "Exemplo — manutenção de servidores rack", "tipo": "Atestado", "emissor": "Cliente B", "titular": "Parceiro",
         "atende": [[["servidores rack", "PowerEdge"], SERV]],
         "proximo": [[["servidores", "servidor"], SERV]]},
    ],
}
TERRITORIOS = {
    "versao": "teste",
    "contas": [
        {"nomes": ["MINISTERIO DO EXEMPLO"], "uf": "DF", "bsb": "Vendedor A", "renovacao": "Renovação X", "cnpjs": ["00000000000191"]},
        {"nomes": ["SECRETARIA DE ESTADO DA SAUDE"], "uf": "ES", "bsb": "Vendedor B", "renovacao": None, "cnpjs": []},
        {"nomes": ["SECRETARIA DE ESTADO DA SAUDE"], "uf": "MG", "bsb": "Vendedor C", "renovacao": None, "cnpjs": []},
        {"nomes": ["UNIVERSIDADE FEDERAL DO EXEMPLO - CENTRO DE PROCESS"], "uf": "SP", "bsb": "Vendedor A", "renovacao": None, "cnpjs": []},
    ],
}


@pytest.fixture
def at():
    return BaseAtestados.from_dict(ATESTADOS)


@pytest.fixture
def te():
    return BaseTerritorios.from_dict(TERRITORIOS)


def test_atende_exige_todos_os_grupos_no_mesmo_texto(at):
    r = at.avaliar(["Manutenção corretiva de servidores rack do datacenter"])
    assert r["nivel"] == "atende"
    assert [a["id"] for a in r["lista"]] == ["servidores"]
    # marca num item e serviço em outro não comprova o atestado
    r = at.avaliar(["Servidores PowerEdge", "Serviço de manutenção predial"])
    assert r["nivel"] is None


def test_proximo_e_melhor_nivel(at):
    assert at.avaliar(["Expansão da rede óptica metropolitana"])["nivel"] == "proximo"
    assert at.avaliar(["Suporte técnico para servidor de arquivos"])["nivel"] == "proximo"
    r = at.avaliar(["Expansão da rede óptica", "Aquisição de solução DWDM"])
    assert r["nivel"] == "atende" and r["lista"][0]["nivel"] == "atende" and "DWDM" in r["lista"][0]["termos"]
    assert at.avaliar(["Aquisição de combustível"])["nivel"] is None
    assert at.avaliar([None, ""])["nivel"] is None


def test_aplicar_comercial_so_avalia_atestado_de_registro_tls(at, te):
    rec = {"tipo": "contratacao", "objeto": "Solução DWDM", "orgao": {"cnpj": "00000000000191", "nome": "MINISTERIO DO EXEMPLO"},
           "unidade": {"uf": "DF"}, "itens": [{"descricao": "Manutenção de servidores rack"}]}
    c = {"tls": True}
    aplicar_comercial(rec, c, at, te)
    assert c["atestados"]["nivel"] == "atende" and len(c["atestados"]["lista"]) == 2
    assert c["territorio"] == {"bsb": "Vendedor A", "renovacao": "Renovação X", "conta": "MINISTERIO DO EXEMPLO", "uf": "DF", "via": "cnpj"}
    c = {"tls": False}
    aplicar_comercial(rec, c, at, te)
    assert "atestados" not in c and c["territorio"]["bsb"] == "Vendedor A"


def test_territorio_por_nome_desempata_pela_uf(te):
    rec = lambda nome, uf, cnpj=None: {"orgao": {"nome": nome, "cnpj": cnpj}, "unidade": {"uf": uf}}
    assert te.territorio(rec("Secretaria de Estado da Saúde", "ES"))["bsb"] == "Vendedor B"
    assert te.territorio(rec("SECRETARIA DE ESTADO DA SAUDE", "MG"))["bsb"] == "Vendedor C"
    # homônimo em UF sem conta: não arrisca
    assert te.territorio(rec("SECRETARIA DE ESTADO DA SAUDE", "RJ")) is None
    # nome da planilha cortado: casa pelo começo
    t = te.territorio(rec("Universidade Federal do Exemplo - Centro de Processamento de Dados", "SP"))
    assert t["bsb"] == "Vendedor A" and t["via"] == "nome"
    # nomes genéricos não identificam conta: cai no dono da UF
    t = te.territorio(rec("União Federal", "DF"))
    assert t["bsb"] == "Vendedor A" and t["via"] == "uf" and t["conta"] is None
    assert te.territorio({"orgao": {}, "unidade": {"nome": "MINISTERIO DO EXEMPLO", "uf": "DF"}})["bsb"] == "Vendedor A"


def test_cnpjs_da_carteira_entram_na_varredura(te):
    assert te.cnpjs() == [{"cnpj": "00000000000191", "nome": "MINISTERIO DO EXEMPLO", "grupo": "Carteira (territórios)"}]
    assert chave("Secretaria  de Estado - Saúde") == "SECRETARIADEESTADOSAUDE"


def _real(cls):
    if not (os.environ.get("SUPABASE_URL") and os.environ.get("SUPABASE_SERVICE_ROLE_KEY")) and not os.environ.get("RADAR_ATESTADOS_FILE"):
        return None
    try:
        return cls.load()
    except Exception:  # noqa: BLE001
        return None


@pytest.mark.skipif(_real(BaseAtestados) is None, reason="base de atestados real (privada) indisponível neste ambiente")
def test_base_real_de_atestados_bem_formada():
    base = _real(BaseAtestados)
    assert base.versao and len(base.atestados) >= 1
    for a in base.atestados:
        assert a.id and a.titulo and (a.atende or a.proximo)
    assert base.avaliar(["Aquisição de combustível para veículos oficiais"])["nivel"] is None


def test_candidatos_ao_crm_automatico():
    from radar.supa import candidatos_crm
    items = [
        {"id": "a", "tipo": "contratacao", "objeto": "x" * 500, "orgao": {"nome": "ORG"}, "unidade": {"uf": "DF"},
         "valor_estimado": 1000, "links": {"pncp": "https://pncp.gov.br/a"},
         "classificacao": {"score": 85, "territorio": {"bsb": "Vendedor A"}}},
        {"id": "b", "tipo": "pca", "classificacao": {"score": 79, "territorio": {"bsb": "Vendedor A"}}},
        {"id": "c", "tipo": "pca", "classificacao": {"score": 95, "territorio": None}},
        {"id": "d", "tipo": "contrato", "classificacao": {"score": 80, "territorio": {"bsb": "Vendedor B"}}},
    ]
    c = candidatos_crm(items, 80)
    assert [(x["item_id"], x["vendedor"]) for x in c] == [("a", "Vendedor A"), ("d", "Vendedor B")]
    assert c[0]["snapshot"]["objeto"] == "x" * 400 and c[0]["snapshot"]["valor"] == 1000 and c[0]["snapshot"]["score"] == 85


def test_sem_conta_vai_para_o_dono_da_uf_e_pca_aprende_a_uf_pelo_cnpj():
    te = BaseTerritorios.from_dict({"versao": "t", "contas": [
        {"nomes": ["ORGAO A1"], "uf": "PR", "bsb": "Vendedor S", "cnpjs": []},
        {"nomes": ["ORGAO A2"], "uf": "PR", "bsb": "Vendedor S", "cnpjs": []},
        {"nomes": ["ORGAO A3"], "uf": "PR", "bsb": "Vendedor N", "cnpjs": []},
        {"nomes": ["CONTA SEM VENDEDOR"], "uf": "PR", "bsb": None, "renovacao": "Renov R", "cnpjs": ["22222222000122"]},
        {"nomes": ["ORGAO B"], "uf": "BA", "bsb": "Vendedor N", "cnpjs": []},
    ]})
    assert te.dono_da_uf() == {"PR": "Vendedor S", "BA": "Vendedor N"}
    # fora da carteira, com UF: vai para quem tem mais contas na UF
    t = te.territorio({"orgao": {"nome": "PREFEITURA DE OUTRA CIDADE", "cnpj": "99999999000199"}, "unidade": {"uf": "PR"}})
    assert (t["bsb"], t["via"], t["uf"]) == ("Vendedor S", "uf", "PR")
    # conta na carteira sem vendedor BSB: idem, preservando conta e renovação
    t = te.territorio({"orgao": {"nome": "X", "cnpj": "22222222000122"}, "unidade": {"uf": "PR"}})
    assert (t["bsb"], t["via"], t["renovacao"], t["conta"]) == ("Vendedor S", "uf", "Renov R", "CONTA SEM VENDEDOR")
    # PCA sem UF: aprende a UF pelas outras compras do mesmo órgão
    pca = {"tipo": "pca", "orgao": {"nome": "AGENCIA ESTADUAL Y", "cnpj": "33333333000133"}, "unidade": {"uf": None}}
    assert te.territorio(pca) is None
    te.aprender_ufs([{"orgao": {"cnpj": "33333333000133"}, "unidade": {"uf": "BA"}}] * 2 + [{"orgao": {"cnpj": "33333333000133"}, "unidade": {"uf": "SE"}}])
    assert te.territorio(pca)["bsb"] == "Vendedor N"
    # UF sem vendedor: continua sem dono
    assert te.territorio({"orgao": {"nome": "Z"}, "unidade": {"uf": "AC"}}) is None
    # ajuste manual na base prevalece sobre a maioria
    te2 = BaseTerritorios.from_dict({"versao": "t", "contas": te.contas, "por_uf": {"pr": "Vendedor N"}})
    assert te2.dono_da_uf()["PR"] == "Vendedor N"


def test_crm_automatico_so_onde_ainda_da_para_agir():
    from radar.supa import candidatos_crm
    base = {"tipo": "contratacao", "classificacao": {"score": 90, "territorio": {"bsb": "V"}}}
    items = [
        dict(base, id="aberta", estagio="propostas_abertas", data_encerramento_proposta="2026-12-30T10:00:00"),
        dict(base, id="vencida", estagio="propostas_abertas", data_encerramento_proposta="2026-12-27T10:00:00"),
        dict(base, id="publicada", estagio="publicada"),
        dict(base, id="julgamento", estagio="julgamento"),
        dict(base, id="contrato", tipo="contrato", estagio="concluida"),
        dict(base, id="pca", tipo="pca", estagio="planejamento"),
        dict(base, id="so_soc", estagio="propostas_abertas", classificacao={"score": None, "territorio": {"bsb": "V"}, "so_soc": True}),
    ]
    ok = [c["item_id"] for c in candidatos_crm(items, 80, ["propostas_abertas", "publicada", "planejamento"], agora="2026-12-28T12:00")]
    assert ok == ["aberta", "publicada", "pca"]
    # sem lista de estágios (configuração antiga): só o prazo vencido sai
    assert [c["item_id"] for c in candidatos_crm(items, 80, None, agora="2026-12-28T12:00")] == ["aberta", "publicada", "julgamento", "contrato", "pca"]


def test_crm_automatico_prazo_em_hora_de_brasilia(monkeypatch):
    """O runner roda em UTC; o prazo do PNCP é hora de Brasília. Edital que fecha daqui a 1h (BRT) ainda entra."""
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo
    from radar.supa import candidatos_crm
    daqui_1h = (datetime.now(ZoneInfo("America/Sao_Paulo")) + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%S")
    item = {"id": "x", "tipo": "contratacao", "estagio": "propostas_abertas", "data_encerramento_proposta": daqui_1h,
            "classificacao": {"score": 90, "territorio": {"bsb": "V"}}}
    assert [c["item_id"] for c in candidatos_crm([item], 80, ["propostas_abertas"])] == ["x"]
