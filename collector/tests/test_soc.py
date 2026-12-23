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
    ("Subscrição IBM QRadar", "QRadar"),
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


def test_dados_reais_ids_conhecidos():
    base = _dados_reais()
    if base is None:
        pytest.skip("dados reais da branch data indisponíveis (RADAR_DADOS_REAIS)")
    d = json.loads((base / "items.json").read_text())
    recs = d if isinstance(d, list) else d.get("items") or []
    achados = {r["id"] for r in recs if isinstance(r, dict) and detectar_soc(_textos(r))["soc"]}
    if not achados and not recs:
        pytest.skip("branch data sem registros")
    # falsos positivos conhecidos da sigla (chipset SoC; MDR de cartão e de repasse) nunca entram
    for rid in ("37344413000101-1-000011/2026", "02366047000107-1-000037/2026", "39223581000166-2-000290/2026"):
        assert rid not in achados
    # se o registro conhecido ainda estiver na base, o SOC dele é detectado
    todos = {r["id"] for r in recs if isinstance(r, dict)}
    for rid in ("44365866000171-1-000010/2026", "60509015000101-1-000212/2026", "00394460000141-1-000764/2026"):
        if rid in todos:
            assert rid in achados
