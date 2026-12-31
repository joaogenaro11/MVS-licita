"""Análise de Compras (PR 1): universo de órgãos, vendedor, situação dos documentos e contagem no Radar.
Dados sintéticos: nenhum órgão, vendedor ou documento real."""
import json

from radar.analise import montar_analise, situacao_doc
from radar.comercial import BaseTerritorios

TERR = BaseTerritorios.from_dict({"versao": "t", "por_uf": {"SC": "Vend Sul"}, "contas": [
    {"uf": "DF", "bsb": "Vend A", "cnpjs": ["11111111000111"], "nomes": ["ORGAO UM"]},
    {"uf": "DF", "bsb": "Vend A", "cnpjs": [], "nomes": ["OUTRO DF"]},
    {"uf": "SP", "bsb": "Vend B", "cnpjs": ["22222222000122"], "nomes": ["ORGAO DOIS"]},
    {"uf": "GO", "bsb": None, "cnpjs": ["33333333000133"], "nomes": ["ORGAO SEM DONO"]},
]})
CFG = [{"cnpj": "11111111000111", "nome": "Órgão Um", "grupo": "Grande porte (primeiro na fila)"},
       {"cnpj": "44444444000144", "nome": "Órgão Fora da Carteira", "grupo": "Judiciário"},
       {"cnpj": "x", "nome": "inválido"}]
REG = [  # base coletada: dá a UF do órgão fora da carteira e o PCA do ano-alvo
    {"tipo": "contratacao", "orgao": {"cnpj": "44444444000144", "nome": "ORGAO QUATRO (PNCP)"}, "unidade": {"uf": "SC"}},
    {"tipo": "pca", "ano": 2027, "orgao": {"cnpj": "22222222000122", "nome": "ORGAO DOIS"}, "unidade": {}},
    {"tipo": "pca", "ano": 2026, "orgao": {"cnpj": "11111111000111", "nome": "ORGAO UM"}, "unidade": {}},
]
TLS = {"tls": True, "score": 90}
PUB = [
    {"tipo": "contratacao", "estagio": "propostas_abertas", "orgao": {"cnpj": "11111111000111"}, "classificacao": TLS},
    {"tipo": "contratacao", "estagio": "julgamento", "orgao": {"cnpj": "11111111000111"}, "classificacao": TLS},
    {"tipo": "ata", "orgao": {"cnpj": "11111111000111"}, "classificacao": TLS},
    {"tipo": "ata", "orgao": {"cnpj": "11111111000111"}, "classificacao": {"soc": True, "so_soc": True}},
    {"tipo": "pca", "ano": 2027, "orgao": {"cnpj": "22222222000122"}, "classificacao": TLS},
]
DOCS = [
    {"orgao_cnpj": "11111111000111", "tipo": "PDTIC", "situacao": "encontrado", "url_oficial": "https://x.gov.br/pdtic.pdf",
     "vigencia_inicio": 2025, "vigencia_fim": 2027, "vigencia_fonte": "titulo", "origem": "coleta"},
    {"orgao_cnpj": "11111111000111", "tipo": "PDTI", "situacao": "encontrado", "url_oficial": "https://x.gov.br/pdti.pdf",
     "vigencia_inicio": 2024, "vigencia_fim": 2026, "origem": "coleta"},
    {"orgao_cnpj": "11111111000111", "tipo": "PETI", "situacao": "nao_localizado", "url_indice": "https://x.gov.br/ti"},
    {"orgao_cnpj": "22222222000122", "tipo": "PDTI", "situacao": "bloqueado", "observacao": "captcha"},
    {"orgao_cnpj": "22222222000122", "tipo": "PETI", "situacao": "encontrado", "url_oficial": "https://y.gov.br/peti.pdf",
     "origem": "manual", "cadastrado_em": "2026-12-28"},
    {"orgao_cnpj": "99999999000199", "tipo": "PDTI", "situacao": "encontrado", "url_oficial": "https://z.gov.br/a.pdf"},
]


def _analise():
    out = montar_analise(orgaos_cfg=CFG, territorios=TERR, docs=DOCS, registros=REG, publicados=PUB, ano_alvo=2027)
    return {o["cnpj"]: o for o in out}


def test_universo_carteira_mais_orgaos_relevantes():
    a = _analise()
    assert set(a) == {"11111111000111", "22222222000122", "33333333000133", "44444444000144"}
    assert a["11111111000111"]["na_carteira"] and a["11111111000111"]["grupos"] == ["Grande porte (primeiro na fila)"]
    assert not a["44444444000144"]["na_carteira"]
    assert a["44444444000144"]["nome"] == "ORGAO QUATRO (PNCP)"   # nome oficial do PNCP prevalece


def test_vendedor_pela_conta_pela_uf_ou_sem_dono():
    a = _analise()
    assert (a["11111111000111"]["vendedor"], a["11111111000111"]["via"]) == ("Vend A", "conta")
    assert (a["44444444000144"]["vendedor"], a["44444444000144"]["via"], a["44444444000144"]["uf"]) == ("Vend Sul", "uf", "SC")
    assert a["33333333000133"]["vendedor"] is None   # conta sem vendedor e GO sem dono: (SEM DONO)


def test_situacao_dos_documentos():
    d = _analise()["11111111000111"]["docs"]
    assert d["PDTIC"]["situacao"] == "encontrado" and d["PDTIC"]["vigencia"] == [2025, 2027]
    assert d["PDTI"]["situacao"] == "vencido" and d["PDTI"]["novo_ciclo_esperado"]
    assert d["PETI"]["situacao"] == "nao_localizado"
    assert d["PCA"]["situacao"] == "nao_verificado"   # PCA 2026 não vale para 2027
    d2 = _analise()["22222222000122"]["docs"]
    assert d2["PDTI"]["situacao"] == "bloqueado"
    assert d2["PETI"]["situacao"] == "encontrado" and d2["PETI"]["vigencia_a_conferir"] and d2["PETI"]["origem"] == "manual"
    assert d2["PCA"] == {"situacao": "encontrado", "origem": "pncp", "vigencia": [2027, 2027], "itens_ti_coletados": 1}
    assert all(v["situacao"] == "nao_verificado" for v in _analise()["33333333000133"]["docs"].values())


def test_vencido_e_novo_ciclo():
    s = situacao_doc({"situacao": "encontrado", "url_oficial": "https://a", "vigencia_fim": 2024}, 2027)
    assert s["situacao"] == "vencido" and not s["novo_ciclo_esperado"]
    assert situacao_doc({"situacao": "encontrado", "url_oficial": "https://a", "vigencia_fim": 2027}, 2027)["situacao"] == "encontrado"
    assert situacao_doc({"situacao": "qualquer"}, 2027)["situacao"] == "nao_verificado"
    assert situacao_doc(None, 2027) == {"situacao": "nao_verificado"}


def test_contagem_no_radar_so_tls_e_aberto():
    a = _analise()
    assert a["11111111000111"]["no_radar"] == {"pca_itens": 0, "oportunidades_abertas": 1, "atas_vigentes": 1}
    assert a["22222222000122"]["no_radar"]["pca_itens"] == 1


def test_sem_territorios_todos_sem_dono():
    out = montar_analise(orgaos_cfg=CFG, territorios=None, docs=[], registros=REG, publicados=PUB, ano_alvo=2027)
    assert {o["cnpj"] for o in out} == {"11111111000111", "44444444000144"}
    assert all(o["vendedor"] is None for o in out)


def test_export_grava_analise_so_no_export(tmp_path, monkeypatch):
    """analise.json sai no diretório do export (que vai ao Supabase) e nada dele entra na base da branch data."""
    from radar.pipeline import export_site
    from radar.ofertas import BaseOfertas
    data = tmp_path / "data"
    data.mkdir()
    rec = {"id": "c1", "tipo": "contratacao", "objeto": "aquisição de switches", "estagio": "propostas_abertas",
           "orgao": {"cnpj": "11111111000111", "nome": "ORGAO UM"}, "unidade": {"uf": "DF"}}
    (data / "items.json").write_text(json.dumps({"items": [rec]}), encoding="utf-8")
    (data / "meta.json").write_text(json.dumps({"gerado_em": "2026-12-28T12:00:00"}), encoding="utf-8")
    antes = {p.name: p.read_text(encoding="utf-8") for p in data.glob("*.json")}
    docs = tmp_path / "docs.json"
    docs.write_text(json.dumps(DOCS), encoding="utf-8")
    monkeypatch.setenv("RADAR_PLANOS_DOCS_FILE", str(docs))
    monkeypatch.setenv("RADAR_TERRITORIOS_JSON", json.dumps({"versao": "t", "contas": [
        {"uf": "DF", "bsb": "Vend A", "cnpjs": ["11111111000111"], "nomes": ["ORGAO UM"]}]}))
    from pathlib import Path
    cfg_dir = Path(__file__).resolve().parents[2] / "config"
    ofertas = BaseOfertas.load(Path(__file__).parent / "fixtures" / "ofertas_sinteticas.json")
    out = tmp_path / "export"
    export_site(data, out, cfg_dir, ofertas)
    a = json.loads((out / "analise.json").read_text(encoding="utf-8"))["items"]
    um = next(o for o in a if o["cnpj"] == "11111111000111")
    assert um["vendedor"] == "Vend A" and um["docs"]["PDTIC"]["situacao"] == "encontrado"
    meta = json.loads((out / "meta.json").read_text(encoding="utf-8"))
    assert meta["analise"]["ano_alvo"] == 2027 and meta["analise"]["fonte_docs"] == "arquivo"
    depois = {p.name: p.read_text(encoding="utf-8") for p in data.glob("*.json")}
    assert depois == antes   # o export não grava na base pública
    assert not any("Vend A" in t or "planos" in t for t in depois.values())


def test_publicar_envia_analise_ao_supabase(tmp_path, monkeypatch):
    import radar.supa as supa
    for nome, items in (("opportunities.json", []), ("atas.json", []), ("analise.json", [{"cnpj": "1"}])):
        (tmp_path / nome).write_text(json.dumps({"items": items}), encoding="utf-8")
    (tmp_path / "meta.json").write_text(json.dumps({"gerado_em": "g"}), encoding="utf-8")
    enviados = []

    class R:
        status_code, text = 201, ""

    def post(url, params=None, headers=None, data=None, timeout=None):
        enviados.extend(r["nome"] for r in json.loads(data))
        return R()
    monkeypatch.setenv("SUPABASE_URL", "https://exemplo.invalid")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "chave-de-teste")
    monkeypatch.setattr(supa.requests, "post", post)
    monkeypatch.setattr(supa.requests, "delete", lambda *a, **k: R())
    assert supa.publicar_export(tmp_path) == {"oportunidades": 0, "atas": 0, "analise": 1}
    assert enviados == ["oportunidades", "atas", "analise", "meta"]


def test_falha_na_analise_nao_derruba_o_export(tmp_path, monkeypatch):
    import radar.analise as an
    from pathlib import Path
    from radar.ofertas import BaseOfertas
    from radar.pipeline import export_site
    data = tmp_path / "data"
    data.mkdir()
    (data / "items.json").write_text(json.dumps({"items": []}), encoding="utf-8")

    def quebra(**_):
        raise ValueError("dado inesperado")
    monkeypatch.setattr(an, "montar_analise", quebra)
    out = tmp_path / "export"
    ofertas = BaseOfertas.load(Path(__file__).parent / "fixtures" / "ofertas_sinteticas.json")
    assert export_site(data, out, Path(__file__).resolve().parents[2] / "config", ofertas) == {"oportunidades": 0, "atas": 0}
    assert not (out / "analise.json").exists()
    assert json.loads((out / "meta.json").read_text(encoding="utf-8"))["analise"]["erro"] == "dado inesperado"


def test_historico_de_soc_por_orgao_com_trecho():
    soc = {"soc": True, "soc_trecho": "…serviços de Centro de Operações de Segurança 24x7…", "soc_termos": ["Centro de operações de segurança"]}
    reg = REG + [
        {"tipo": "contratacao", "id": "11111111000111-1-000001/2024", "data_publicacao": "2024-03-01T10:00:00",
         "objeto": "SOC 24x7", "orgao": {"cnpj": "11111111000111"}, "classificacao": soc,
         "links": {"pncp": "https://pncp.gov.br/app/editais/11111111000111/2024/1"}},
        {"tipo": "contrato", "id": "c2", "data_assinatura": "2025-06-10", "orgao": {"cnpj": "11111111000111"},
         "classificacao": soc},
        {"tipo": "ata", "id": "sem-trecho", "data_publicacao": "2026-01-01", "orgao": {"cnpj": "11111111000111"},
         "classificacao": {"soc": True}},                       # sem trecho: não aparece
        {"tipo": "pca", "ano": 2027, "orgao": {"cnpj": "11111111000111"}, "classificacao": soc},
        {"tipo": "pca", "ano": 2026, "orgao": {"cnpj": "11111111000111"}, "classificacao": soc},
        {"tipo": "contratacao", "id": "fora", "orgao": {"cnpj": "99999999000199"}, "classificacao": soc},
    ]
    out = {o["cnpj"]: o for o in montar_analise(orgaos_cfg=CFG, territorios=TERR, docs=[], registros=reg,
                                                  publicados=[], ano_alvo=2027)}
    s = out["11111111000111"]["soc"]
    assert (s["compras"], s["pca_ano_alvo"], s["ultima"]) == (2, 1, "2025-06-10")
    assert [e["id"] for e in s["evidencias"]] == ["c2", "11111111000111-1-000001/2024"]
    assert all(e["trecho"] for e in s["evidencias"])
    assert s["evidencias"][1]["link"].startswith("https://pncp.gov.br/")
    assert out["22222222000122"]["soc"] == {"compras": 0, "pca_ano_alvo": 0, "ultima": None, "evidencias": []}
    assert "99999999000199" not in out
