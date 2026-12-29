"""Detector de SOC (radar/soc.py).

Casos REAIS: trechos de registros públicos do PNCP (branch `data`), com o id do registro. Casos SINTÉTICOS:
frases montadas para cobrir cada regra. Nenhum dado comercial ou da IBM entra aqui."""
import json
import os
from pathlib import Path

import pytest

from radar.soc import detectar_soc


def soc(*textos):
    return detectar_soc(textos)


# ---------- casos reais (trechos do PNCP; id do registro no comentário) ----------

REAIS_POSITIVOS = [
    # (id, texto, termo esperado entre os termos devolvidos)
    ("00394460000141-1-000764/2026",
     "Contratação de empresa prestação de Serviços Gerenciados de Segurança Operacional Cibernética (SOC), "
     "no modelo de Cyber Fusion Center (CFC)", "Cyber Fusion Center"),
    ("04034872000121-1-000096/2026",
     "Serviço de Monitoramento, detecção e resposta a incidentes de segurança da informação, por meio de um SOC, "
     "Blue Team", "Detecção e resposta a incidentes"),
    ("44365866000171-1-000010/2026",
     "Contratação de serviços técnicos especializados em Segurança Cibernética (Security Operations Center – SOC), "
     "compreendendo o gerenciamento, a operação e a resposta a eventos e requisições de segurança", "Security Operations Center"),
    ("60509015000101-1-000212/2026",
     "SERVIÇOS DE SEGURANÇA CIBERNÉTICA, PRESTADOS DE FORMA ININTERRUPTA POR MEIO DE CENTRO DE OPERAÇÕES DE SEGURANÇA (SOC)",
     "Centro de operações de segurança"),
    ("46444790000103-1-000034/2026",
     "SOLUÇÃO INTEGRADA DE FIREWALL, INFRAESTRUTURA EM NUVEM, MONITORAMENTO, SIEM, SOC, NOC E GESTÃO DE SERVIDORES E REDES",
     "SIEM"),
    ("87297982000103-1-000244/2026",
     "SEGURANÇA DE BORDA NA FORMA DE FIREWALL, SEGURANÇA DE ENDPOINTS (ANTIVÍRUS) E MONITORAMENTO (SOC) EM MODALIDADE SECAAS",
     "SOC (sigla, com contexto de segurança)"),
    ("34839420000188-1-000023/2026",
     "SERVIÇO CONTINUADO DE OPERAÇÃO DE DEFESA ATIVA E RESPOSTA A INCIDENTES (SOC) MONITORAMENTO INTEGRADO DAS PLATAFORMAS; "
     "GESTÃO DE INCIDENTES; GOVERNANÇA CIBERNÉTICA", "SOC (sigla, com contexto de segurança)"),
    ("00497560000101-1-000337/2026",
     "serviços de monitoramento, detecção e resposta (MDR) em regime 24x7x365, e treinamento técnico oficial, "
     "visando à proteção do patrimônio digital", "MDR"),
    ("29507878000108-1-000011/2026",
     "Contratação de Serviços Gerenciados de Segurança (MSS - Managed Security Services), abrangendo, de forma integrada e "
     "contínua: serviço de gestão de vulnerabilidades, serviço de monitoramento e resposta", "Serviços gerenciados de segurança"),
    ("23098510000149-1-000083/2026",
     "SERVIÇO DE GERENCIAMENTO E MONITORAMENTO DA SOLUÇÃO DE FIREWALL (NGFW), DE DESEMPENHO E DE INCIDENTES DE SEGURANÇA, "
     "EM REGIME 24X7, CONFORME NÍVEIS DE SERVIÇO", "Monitoramento de segurança 24x7"),
    ("26989715000102-1-001026/2026",
     "treinamentos Fortinet para membros da Equipe de Prevenção, Tratamento e Resposta a Incidentes Cibernéticos do "
     "Ministério Público do Trabalho", "Resposta a incidentes de segurança"),
]

REAIS_NEGATIVOS = [
    ("37344413000101-1-000011/2026",   # "SoC" = system on chip (notebook)
     "Processador: Intel Core i5-1240P (12 núcleos, 16 threads, cache de 12 MB)Chipset: SoC (System on Chip)Placa Gráfica"),
    ("02366047000107-1-000037/2026",   # MDR = taxa de desconto de cartão
     "Administração - Cobrança Taxa de administração (MDR) para transações realizadas por cartão de crédito à vista"),
    ("39223581000166-2-000290/2026",   # MDR = Ministério do Desenvolvimento Regional
     "além das unidades adjacentes no município de Rio das Ostras, RJ, conforme Contrato de Repasse n° 913411/2021/MDR/CAIXA"),
    ("03238755000117-1-000026/2024-000001",   # firewall gerenciado puro (atas): não é SOC
     "Contratação de empresa para prestação de serviço gerenciado de segurança de perímetro (firewall) na estrutura de "
     "rede da câmara municipal de sorriso pelo período de 36 meses."),
    ("00497560000101-1-000210/2025-000001",   # NGFW com SD-WAN, "Serviço Gerenciado de Segurança da Informação"
     "Contratação de empresa especializada em segurança cibernética para prestação de Serviço Gerenciado de Segurança da "
     "Informação, composta por equipamento para proteção de perímetro do tipo NGFW com SD-WAN, suporte e garantia."),
]


@pytest.mark.parametrize("rid,texto,termo", REAIS_POSITIVOS, ids=[c[0] for c in REAIS_POSITIVOS])
def test_casos_reais_positivos(rid, texto, termo):
    r = soc(texto)
    assert r["soc"], rid
    assert termo in r["termos"], (rid, r["termos"])
    assert r["trecho"]


@pytest.mark.parametrize("rid,texto", REAIS_NEGATIVOS, ids=[c[0] for c in REAIS_NEGATIVOS])
def test_casos_reais_falsos_positivos_da_sigla(rid, texto):
    r = soc(texto)
    assert r == {"soc": False, "termos": [], "trecho": None}, rid


# ---------- termos fortes (bastam sozinhos) ----------

@pytest.mark.parametrize("texto,termo", [
    ("Contratação de centro de operações de segurança cibernética", "Centro de operações de segurança"),
    ("CENTRO DE OPERACOES DE SEGURANCA gerenciado", "Centro de operações de segurança"),
    ("Security Operations Center as a service", "Security Operations Center"),
    ("Licenças de SIEM com retenção de 12 meses", "SIEM"),
    ("Subscrição de plataforma SIEM QRadar", "QRadar"),
    ("Splunk Enterprise Security com 100 GB/dia", "Splunk Enterprise Security"),
    ("Microsoft Sentinel para coleta de logs", "Microsoft Sentinel"),
    ("Plataforma de Managed Detection and Response", "MDR (detecção e resposta gerenciada)"),
    ("Serviço MSSP para o órgão", "MSSP"),
    ("Constituição da ETIR do órgão", "ETIR"),
    ("Apoio ao CSIRT institucional", "CSIRT"),
    ("Serviço de inteligência de ameaças cibernéticas", "Inteligência de ameaças"),
    ("Threat Intelligence feed", "Inteligência de ameaças"),
    ("Operação NOC/SOC 24x7", "NOC/SOC"),
    ("Detecção e resposta a incidentes em endpoints", "Detecção e resposta a incidentes"),
    ("Plantão de resposta a incidentes de segurança da informação", "Resposta a incidentes de segurança"),
])
def test_termos_fortes_sozinhos(texto, termo):
    r = soc(texto)
    assert r["soc"] and termo in r["termos"], (texto, r)


def test_palavra_inteira_nunca_pedaco():
    assert not soc("Retirada de entulho e fornecimento de insumos com etiqueta")["soc"]       # etir em "retirada"
    assert not soc("Compra de siemens e componentes elétricos")["soc"]                         # SIEM em "siemens"
    assert not soc("Aquisição de sociedade protética")["soc"]


# ---------- monitoramento de segurança 24x7 ----------

def test_monitoramento_de_seguranca_24x7():
    assert "Monitoramento de segurança 24x7" in soc("Monitoramento de segurança da informação 24x7 da rede")["termos"]
    assert "Monitoramento de segurança 24x7" in soc("monitoramento de ameaças cibernéticas em regime ininterrupto")["termos"]


def test_monitoramento_sem_seguranca_digital_ou_sem_regime_nao_conta():
    assert not soc("Monitoramento de segurança patrimonial 24 horas com vigilantes")["soc"]       # vigilância física
    assert not soc("Monitoramento 24x7 do consumo de energia do prédio")["soc"]                    # sem segurança digital
    assert not soc("Monitoramento de segurança da informação trimestral por amostragem")["soc"]    # sem regime contínuo


# ---------- a sigla SOC e as outras ambíguas ----------

def test_soc_so_conta_com_contexto_de_seguranca():
    assert soc("Serviço de SOC para monitoramento de incidentes")["soc"]
    assert soc("Operação de SOC e resposta a ameaças")["soc"]
    assert not soc("Contratação de SOC")["soc"]                                   # sem contexto nenhum


@pytest.mark.parametrize("texto", [
    "Notebook com SoC (System on Chip) e segurança biométrica",                  # system on chip
    "Chipset SoC Qualcomm com monitoramento de segurança do sistema",            # grafia mista SoC
    "Relatório SOC 2 Type II da fornecedora de segurança da informação",         # auditoria SOC 2
    "Serviços de saúde ocupacional (SOC) e segurança do trabalho",               # SOC = atestado de saúde ocupacional
    "Soc. Anônima de Segurança e Monitoramento 24 horas",                        # abreviação de Sociedade
    "Bateria com monitoramento de segurança do estado de carga (SOC)",           # state of charge
])
def test_soc_falsos_positivos_sinteticos(texto):
    assert not soc(texto)["soc"], texto


def test_mdr_mss_soar_exigem_contexto():
    assert soc("Serviço de MDR com monitoramento 24x7 de endpoints")["soc"]
    assert soc("Plataforma SOAR para automação da resposta a incidentes")["soc"]
    assert not soc("Taxa de administração MDR para cartão de crédito")["soc"]
    assert not soc("Convênio MDR 2021 para pavimentação")["soc"]
    assert not soc("Equipamento para soar o alarme de incêndio com segurança")["soc"]


# ---------- correções da revisão: um bloco por caso, positivos e negativos ----------

# 1. "Ltda", "S/A", sociedade, associação e cooperativa na vizinhança NÃO anulam a sigla SOC
@pytest.mark.parametrize("texto", [
    "SOC de segurança cibernética prestado pela Empresa X Ltda",
    "Serviço de SOC com monitoramento de incidentes pela Segurança Digital S/A",
    "Contratação de SOC para detecção de ameaças junto à Cooperativa de Tecnologia",
    "Serviço de SOC e resposta a incidentes fornecido por associação de municípios",
    "SOC (monitoramento de segurança) da Sociedade de Tecnologia da Informação",
])
def test_soc_com_ltda_sa_cooperativa_por_perto_continua_valendo(texto):
    assert soc(texto)["soc"], texto


def test_soc_abreviacao_de_sociedade_continua_anulada():
    assert not soc("Soc. Anônima de Segurança e Monitoramento 24 horas")["soc"]
    assert not soc("Soc. Civil de Segurança cibernética ltda")["soc"]
    assert not soc("Soc. Coop. de monitoramento de incidentes")["soc"]


# 2. SOAR, MDR e MSS só na grafia original em maiúsculas
@pytest.mark.parametrize("texto", [
    "Para soar o alerta de incidente de segurança",
    "Equipamento para soar o alarme de incêndio com monitoramento de segurança",
    "A sirene vai Soar no incidente de ameaça",
    "taxa mdr de incidente de segurança com cartão",
    "serviço mss de segurança e monitoramento",
    "Serviço Mdr de segurança 24x7",
])
def test_soar_mdr_mss_em_minusculas_nao_contam(texto):
    assert not soc(texto)["soc"], texto


@pytest.mark.parametrize("texto,termo", [
    ("Plataforma SOAR para automação da resposta a incidentes de segurança", "SOAR"),
    ("SERVIÇO DE MDR COM MONITORAMENTO 24X7 DE ENDPOINTS", "MDR"),
    ("Serviço de MSS para monitoramento de segurança e vulnerabilidades", "MSS"),
])
def test_soar_mdr_mss_em_maiusculas_contam(texto, termo):
    assert termo in soc(texto)["termos"], (texto, soc(texto))


# 3. "tratamento e resposta a incidentes" exige qualificador de segurança digital por perto
@pytest.mark.parametrize("texto", [
    "Equipe de tratamento e resposta a incidentes da Defesa Civil municipal",
    "Capacitação em tratamento e resposta a incidentes de trânsito e acidentes viários",
    "Protocolo de tratamento e resposta a incidentes na saúde, com atendimento de urgência",
    "Tratamento e resposta a incidentes no sistema de informação em saúde do município",   # informação sem ser de segurança
    "Tratamento e resposta a incidentes ambientais; segurança da informação em outro item",   # qualificador em outra frase
])
def test_tratamento_e_resposta_sem_qualificador_nao_marca(texto):
    assert not soc(texto)["soc"], texto


@pytest.mark.parametrize("texto", [
    "Equipe de Prevenção, Tratamento e Resposta a Incidentes Cibernéticos",
    "Tratamento e resposta a incidentes de segurança da informação",
    "Equipe de tratamento e resposta a incidentes em redes de computadores da instituição",
    "Capacitação da equipe de tratamento e resposta a incidentes (segurança da informação)",
    "Curso de tratamento e resposta a incidentes para a ETIR do órgão",
])
def test_tratamento_e_resposta_com_qualificador_marca(texto):
    r = soc(texto)
    assert r["soc"] and ("Resposta a incidentes de segurança" in r["termos"] or "ETIR" in r["termos"]), (texto, r)


# 4. a janela do monitoramento 24x7 não cruza fim de frase
@pytest.mark.parametrize("texto", [
    "Monitoramento de câmeras 24 horas; treinamento em segurança da informação",
    "Monitoramento de câmeras 24 horas. Treinamento em segurança da informação",
    "Monitoramento de câmeras 24 horas | treinamento em segurança da informação",
    "Monitoramento de câmeras 24 horas\n\nTreinamento em segurança da informação",
    "Monitoramento de câmeras 24 horas\n- Treinamento em segurança da informação",
    "Treinamento em segurança da informação; Monitoramento de câmeras 24 horas",     # e para o outro lado
])
def test_monitoramento_nao_cruza_fim_de_frase(texto):
    assert "Monitoramento de segurança 24x7" not in soc(texto)["termos"], texto


@pytest.mark.parametrize("texto", [
    "Monitoramento de segurança da informação 24x7 da rede",
    "Monitoramento da segurança da\ninformação em regime\n24x7",   # quebra de linha simples do PNCP, no meio da frase
    "Itens: cadeiras; monitoramento de incidentes de segurança em regime ininterrupto",
])
def test_monitoramento_na_mesma_frase_marca(texto):
    assert "Monitoramento de segurança 24x7" in soc(texto)["termos"], texto


# 5. inteligência de ameaças exige contexto de segurança digital
@pytest.mark.parametrize("texto", [
    "Inteligência de ameaças biológicas à lavoura de soja",
    "Serviço de inteligência de ameaças a plantações e pragas",
    "Curso sobre inteligência em ameaças naturais e defesa civil",
    "Inteligência de ameaças",
])
def test_inteligencia_de_ameacas_sem_contexto_nao_marca(texto):
    assert not soc(texto)["soc"], texto


@pytest.mark.parametrize("texto", [
    "Serviço de inteligência de ameaças cibernéticas",
    "Inteligência de ameaças para a segurança da informação do órgão",
    "Plataforma XDR com gestão de vulnerabilidades e inteligência de ameaças",
    "Threat Intelligence feed",
    "Cyber Threat Intelligence",
])
def test_inteligencia_de_ameacas_com_contexto_marca(texto):
    assert "Inteligência de ameaças" in soc(texto)["termos"], (texto, soc(texto))


# 6. serviços gerenciados de segurança: firewall gerenciado puro não é SOC
@pytest.mark.parametrize("texto", [
    "Serviço gerenciado de segurança de perímetro (firewall) para a rede da câmara",
    "Serviços Gerenciados de Segurança com NGFW e SD-WAN, suporte e garantia",
    "Managed Security Services de firewall UTM",
    "Serviços gerenciados de segurança (MSS) para firewall",
])
def test_firewall_gerenciado_puro_nao_e_soc(texto):
    assert not soc(texto)["soc"], (texto, soc(texto))


@pytest.mark.parametrize("texto", [
    "Serviços gerenciados de segurança de firewall com SOC 24x7",
    "Serviços gerenciados de segurança de firewall, com SIEM",
    "Serviços gerenciados de segurança de firewall, incluindo monitoramento dos eventos",
    "Serviços gerenciados de segurança de firewall com resposta a incidentes",
    "Contratação de serviços gerenciados de segurança, abrangendo gestão de vulnerabilidades",      # sem firewall
])
def test_servicos_gerenciados_com_soc_siem_monitoramento_ou_sem_firewall_marca(texto):
    assert "Serviços gerenciados de segurança" in soc(texto)["termos"], (texto, soc(texto))


# 7. normalização rápida: texto inteiro de uma vez; mesmo resultado do caminho lento, posições e trecho no original
@pytest.mark.parametrize("texto", [
    "Contratação de serviço de SIEM", "Serviço de SIEM — coleta e correlação de logs ﬁnanceiros",
    "SEGURANÇA DA INFORMAÇÃO: MONITORAMENTO ININTERRUPTO", "Çñü ½ º ª İstanbul ﬁta", "e\u0301 acento combinado",
    "", "texto simples sem acento",
])
def test_normalizacao_rapida_igual_a_lenta(texto):
    from radar.soc import _normalizar, _normalizar_lento
    n, pos = _normalizar(texto)
    n2, pos2 = _normalizar_lento(texto)
    assert n == n2 and list(pos) == pos2


def test_trecho_usa_o_texto_publicado_com_acentos():
    r = soc("AQUISIÇÃO DE LICENÇAS — contratação de serviço de SIEM e correlação de eventos de segurança, informação ao órgão")
    assert r["soc"] and "AQUISIÇÃO" in r["trecho"] and "SIEM" in r["trecho"]
    r = soc("Pregão nº 12/2026 — Aquisição de licença QRadar (SIEM) para o órgão, inclusive manutenção e atualização")
    assert "Aquisição" in r["trecho"]


def test_texto_sem_pista_nao_e_analisado(monkeypatch):
    import radar.soc as m
    chamadas = []
    monkeypatch.setattr(m, "_monitoramento_seguranca", lambda n: chamadas.append(n) or None)
    assert not m.detectar_soc(["Aquisição de cadeiras e mesas de escritório", "Café, açúcar e água mineral"])["soc"]
    assert chamadas == []


# ---------- retorno ----------

def test_formato_do_retorno_e_trecho():
    r = soc("Objeto genérico", "Contratação de serviço de SIEM para o tribunal, com coleta de logs " * 3)
    assert set(r) == {"soc", "termos", "trecho"}
    assert r["termos"] == ["SIEM"]
    assert "SIEM" in r["trecho"]
    assert soc(None, "", "Aquisição de cadeiras") == {"soc": False, "termos": [], "trecho": None}


def test_cada_texto_e_avaliado_sozinho():
    # a sigla num texto não ganha contexto de outro texto
    assert not soc("Contratação de SOC", "segurança da informação")["soc"]


# ---------- sobre os dados reais (só roda se a branch `data` estiver disponível) ----------

def _dados_reais():
    base = os.environ.get("RADAR_DADOS_REAIS")
    return Path(base) if base and (Path(base) / "items.json").exists() else None


def _textos(r):
    t = [r.get("objeto"), r.get("info_complementar")]
    c = r.get("compra") or {}
    t += [c.get("objeto"), c.get("info_complementar")]
    t += [(i.get("descricao") if isinstance(i, dict) else i) for i in (r.get("itens") or [])]
    if r.get("itens_texto"):
        t += r["itens_texto"].split(" | ")
    return t


def _registros_reais(base):
    """Todos os registros de items.json e atas.json (cada arquivo é {"items": [...]} ou uma lista)."""
    recs = []
    for nome in ("items.json", "atas.json"):
        arq = base / nome
        assert arq.exists(), f"{nome} não existe em {base}"
        d = json.loads(arq.read_text())
        recs += [r for r in (d if isinstance(d, list) else d.get("items") or []) if isinstance(r, dict)]
    return recs


# ids que o detector precisa marcar (positivos) e que nunca podem entrar (chipset SoC; MDR de cartão e de repasse;
# firewall gerenciado das atas)
REAIS_IDS_POSITIVOS = ("44365866000171-1-000010/2026", "60509015000101-1-000212/2026", "00394460000141-1-000764/2026")
REAIS_IDS_NEGATIVOS = ("37344413000101-1-000011/2026", "02366047000107-1-000037/2026", "39223581000166-2-000290/2026",
                       "03238755000117-1-000026/2024-000001", "00497560000101-1-000210/2025-000001")


def test_dados_reais_ids_conhecidos():
    base = _dados_reais()
    if base is None:
        pytest.skip("dados reais da branch data indisponíveis (RADAR_DADOS_REAIS)")
    recs = _registros_reais(base)
    por_id = {r["id"]: r for r in recs if r.get("id")}
    # com os dados reais montados, um id esperado que sumiu é falha (não pula): o teste não pode passar vazio
    faltando = [i for i in REAIS_IDS_POSITIVOS + REAIS_IDS_NEGATIVOS if i not in por_id]
    assert not faltando, f"ids esperados ausentes em items.json/atas.json: {faltando}"
    for rid in REAIS_IDS_POSITIVOS:
        assert detectar_soc(_textos(por_id[rid]))["soc"], rid
    for rid in REAIS_IDS_NEGATIVOS:
        assert not detectar_soc(_textos(por_id[rid]))["soc"], rid


# 8. "incidentes de segurança pública" (polícia, defesa civil) não é resposta a incidentes de segurança digital
@pytest.mark.parametrize("texto", [
    "Sistema de despacho para resposta a incidentes de segurança pública",
    "Central de resposta a incidentes de segurança pública do município",
    "Resposta de incidentes de Segurança Pública com monitoramento 24x7",
    "Monitoramento 24 horas dos incidentes de segurança pública por câmeras",
    "Tratamento e resposta a incidentes de segurança pública (firewall do batalhão)",
    "Inteligência de ameaças a incidentes de segurança pública",
])
def test_incidentes_de_seguranca_publica_nao_marca(texto):
    assert not soc(texto)["soc"], (texto, soc(texto))


@pytest.mark.parametrize("texto", [
    "Serviço de resposta a incidentes de segurança da informação",
    "Resposta a incidentes de segurança",
    "Resposta a incidentes de segurança. Segurança pública não faz parte do escopo",   # a frase seguinte não anula
    "Resposta a incidentes cibernéticos",
    "Monitoramento 24x7 de incidentes de segurança",
])
def test_resposta_a_incidentes_de_seguranca_digital_continua_marcando(texto):
    assert soc(texto)["soc"], (texto, soc(texto))


# 9. MSS sozinho também é firewall gerenciado puro (antes só "serviços gerenciados de segurança" era tratado assim)
@pytest.mark.parametrize("texto", [
    "Serviços de MSS com firewall",
    "Serviços de MSS (managed security) com firewall NGFW",
])
def test_mss_sozinho_com_firewall_nao_e_soc(texto):
    assert not soc(texto)["soc"], (texto, soc(texto))


def test_mss_com_siem_ou_monitoramento_continua_marcando():
    assert soc("Serviços de MSS com firewall e SIEM")["soc"]
    assert "MSS" in soc("Serviços de MSS com firewall e monitoramento dos eventos")["termos"]


# 10. LIMITES CONHECIDOS, fixados de propósito (não são o comportamento ideal; mudar a regra exige decisão do João)
def test_limite_lista_sem_marcador_junta_itens_e_marca_monitoramento_24x7():
    """Texto do PNCP vem quebrado em ~70 colunas, então uma quebra de linha simples não corta a frase. Uma lista com
    um item por linha, sem marcador nem ponto, junta os itens e marca monitoramento 24x7."""
    r = soc("Monitoramento de câmeras 24 horas\nTreinamento em segurança da informação")
    assert r["soc"] and r["termos"] == ["Monitoramento de segurança 24x7"], r
    # com ponto, marcador ou ponto e vírgula entre os itens, a frase é cortada e não marca
    for sep in [".\n", ";\n", "\n- ", "\n\n"]:
        assert not soc(f"Monitoramento de câmeras 24 horas{sep}Treinamento em segurança da informação")["soc"], sep


def test_limite_soc_lite_sem_termo_de_soc_fica_de_fora():
    """Gerenciado + NGFW + logs + correlação de eventos, sem SOC/SIEM/monitoramento/incidente, não marca (SOC-lite)."""
    assert not soc("Serviços gerenciados de segurança, NGFW, gestão de logs e correlação de eventos")["soc"]


# 11. cada texto é limitado a MAX_TEXTO caracteres antes de normalizar
def test_texto_gigante_so_analisa_os_primeiros_50_mil_caracteres():
    from radar.soc import MAX_TEXTO
    assert MAX_TEXTO == 50_000
    enchimento = "Descrição genérica do item de papelaria. " * 2000
    assert len(enchimento) > MAX_TEXTO
    assert soc("Contratação de SIEM. " + enchimento)["soc"]                    # dentro do limite: marca
    assert not soc(enchimento + " Contratação de SIEM.")["soc"]                 # depois do limite: ignorado
    r = soc("a" * (MAX_TEXTO - 4) + " SIEM")                                    # termo cortado ao meio pelo limite: não marca
    assert not r["soc"], r
    assert soc("a" * (MAX_TEXTO - 10) + " SIEM")["soc"]                         # termo inteiro antes do limite: marca


def test_nao_ha_mais_tem_soc():
    import radar.soc as m
    assert not hasattr(m, "tem_soc")


# 12. segurança que não é digital (pública, patrimonial, trânsito, hídrica...) só anula quando a frase não traz qualificador digital
@pytest.mark.parametrize("texto", [
    "Centro de operações de segurança pública do estado",
    "Contratação de Centro de Operações de Segurança Patrimonial 24x7",
    "Central de operações de segurança do trânsito municipal",
    "Centro de operações de segurança hídrica de barragens",
    "Detecção e resposta a incidentes de incêndio na floresta",
    "Detecção e resposta a incidentes ambientais",
    "Tratamento e resposta a incidentes de segurança pública (firewall do batalhão)",
    "Centro integrado de segurança pública: monitoramento 24 horas de ameaças",
    "Centro de comando: segurança patrimonial, monitoramento ininterrupto de ameaças",
])
def test_seguranca_nao_digital_nao_marca(texto):
    assert not soc(texto)["soc"], (texto, soc(texto))


@pytest.mark.parametrize("texto, termo", [
    ("Centro de operações de segurança pública e cibernética", "Centro de operações de segurança"),
    ("Centro de operações de segurança pública, com SIEM", "Centro de operações de segurança"),
    ("Centro de operações de segurança da informação", "Centro de operações de segurança"),
    ("Centro de operações de segurança pública. Outro item: centro de operações de segurança cibernética",
     "Centro de operações de segurança"),            # a primeira ocorrência é física, a segunda vale
    ("Detecção e resposta a incidentes de segurança da informação", "Detecção e resposta a incidentes"),
    ("Detecção e resposta a incidentes em endpoints", "Detecção e resposta a incidentes"),
    ("Detecção e resposta a incidentes de segurança", "Detecção e resposta a incidentes"),
    ("Resposta a incidentes de segurança pública e cibernética", "Resposta a incidentes de segurança"),
    ("Tratamento e resposta a incidentes de segurança pública e cibernética (ETIR)", "Resposta a incidentes de segurança"),
    ("Segurança pública e cibernética: monitoramento 24 horas de ameaças", "Monitoramento de segurança 24x7"),
])
def test_seguranca_digital_junto_da_fisica_continua_marcando(texto, termo):
    assert termo in soc(texto)["termos"], (texto, soc(texto))


# 13. formas por extenso: central de operações de segurança (COS) e gerenciamento de eventos e informações de segurança
@pytest.mark.parametrize("texto, termo", [
    ("Central de Operações de Segurança (COS) 24x7", "Centro de operações de segurança"),
    ("Contratação de central de operações de segurança para o tribunal", "Centro de operações de segurança"),
    ("Solução de gerenciamento de eventos e informações de segurança", "SIEM"),
    ("Plataforma de gerenciamento de informações e eventos de segurança", "SIEM"),
])
def test_formas_por_extenso_marcam(texto, termo):
    assert termo in soc(texto)["termos"], (texto, soc(texto))


def test_gerenciamento_de_eventos_sem_seguranca_nao_marca():
    assert not soc("Gerenciamento de eventos e informações culturais do município")["soc"]
    assert not soc("Central de operações logísticas")["soc"]


# 14. consistência: cada termo forte e cada condicional é detectado a partir de um exemplo (a pré-checagem _PISTA não o corta)
EXEMPLOS = {
    "Centro de operações de segurança": "Centro de Operações de Segurança",
    "Security Operations Center": "Security Operations Center",
    "Cyber Fusion Center": "Cyber Fusion Center",
    "NOC/SOC": "NOC/SOC",
    "SOC como serviço": "SOCaaS",
    "SIEM": "plataforma SIEM",
    "QRadar": "QRadar",
    "Splunk Enterprise Security": "Splunk Enterprise Security",
    "Microsoft Sentinel": "Microsoft Sentinel",
    "Google Chronicle": "Google Chronicle",
    "ArcSight": "ArcSight",
    "LogRhythm": "LogRhythm",
    "Exabeam": "Exabeam",
    "Securonix": "Securonix",
    "Cortex XSIAM/XSOAR": "XSIAM",
    "Wazuh": "Wazuh",
    "MSSP": "MSSP",
    "Serviços gerenciados de segurança": "Serviços gerenciados de segurança com monitoramento",
    "MDR (detecção e resposta gerenciada)": "Managed Detection and Response",
    "Orquestração e resposta de segurança (SOAR)": "Security Orchestration",
    "Detecção e resposta a incidentes": "Detecção e resposta a incidentes cibernéticos",
    "Resposta a incidentes de segurança": "Resposta a incidentes de segurança",
    "ETIR": "ETIR",
    "CSIRT": "CSIRT",
    "Inteligência de ameaças": "Cyber Threat Intelligence",
}


def test_todo_termo_forte_tem_exemplo_e_e_detectado():
    import radar.soc as m
    assert set(EXEMPLOS) == {r for r, _ in m.FORTES}, "termo novo em FORTES sem exemplo (ou exemplo de termo que saiu)"
    for rotulo, texto in EXEMPLOS.items():
        assert rotulo in soc(texto)["termos"], (rotulo, soc(texto))
    assert {r for r, _, _ in m.CONDICIONAIS} <= set(m.ORDEM_ROTULO)       # todo condicional tem posição de exibição
    assert set(m.VALIDADORES) <= set(m.ORDEM_ROTULO)


def test_probe_classes_de_soc_no_csv_do_pca():
    from radar.probe import classes_soc_no_csv
    cab = ("Unidade Responsável;Código da Classificação Superior (Classe/Grupo);Nome da Classificação Superior (Classe/Grupo);"
           "Descrição do Item;Nome da Futura Contratação;Nome do PDM do Item")
    csv_txt = "\ufeff" + "\n".join([
        cab,
        "U1;162;SERVIÇOS DE GERENCIAMENTO EM TIC;Serviços de Centro de Operações de Segurança - 24x7;SOC;",
        "U1;162;SERVIÇOS DE GERENCIAMENTO EM TIC;Serviço de service desk;Atendimento;",
        "U1;852;SERVIÇOS DE INVESTIGAÇÃO E SEGURANÇA;Vigilância patrimonial armada;Vigilância;",
    ])
    n, todas, soc, ex = classes_soc_no_csv(csv_txt)
    assert n == 3
    assert soc == {("162", "SERVIÇOS DE GERENCIAMENTO EM TIC"): 1}
    assert todas[("162", "SERVIÇOS DE GERENCIAMENTO EM TIC")] == 2
    assert "Centro de Operações" in ex[("162", "SERVIÇOS DE GERENCIAMENTO EM TIC")]
