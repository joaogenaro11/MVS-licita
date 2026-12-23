"""Detector de SOC (Security Operations Center) sobre os textos públicos de um registro.

Serve ao filtro SOC do Radar: marca contratações, atas e itens de PCA que falam de centro de operações de
segurança e serviços afins (SIEM, MDR/MSSP, resposta a incidentes, ETIR/CSIRT, inteligência de ameaças...).

Regras (sem acento e sem diferenciar maiúsculas; palavra inteira):
  * **Termos fortes** bastam sozinhos: nomes por extenso ("centro de operações de segurança", "security
    operations center", "managed security services", "detecção e resposta a incidentes"), ferramentas de SIEM
    (SIEM, QRadar, Splunk Enterprise Security, Microsoft Sentinel...) e siglas sem outro uso (ETIR, CSIRT, MSSP).
  * **Siglas ambíguas** (SOC, MDR, SOAR, MSS) só contam com **contexto de segurança** por perto (segurança,
    cibernética, incidentes, ameaças, monitoramento, SIEM, 24x7...) e **sem contexto que as anule**:
    "SoC"/system on chip, "Soc." de Sociedade, SOC 2 (relatório de auditoria), saúde ocupacional, "taxa de
    administração (MDR)" de cartão, repasse do MDR (Ministério do Desenvolvimento Regional), "soar" o alarme...
  * **Monitoramento de segurança 24x7**: monitoramento + segurança digital (informação, cibernética, incidentes,
    ameaças) + regime contínuo (24x7, 24 horas, ininterrupto) no mesmo trecho. Segurança patrimonial/CFTV não conta.

A marca fica só na classificação privada (Supabase): o branch `data` público não recebe a classificação.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Iterable

JANELA_CONTEXTO = 120   # caracteres de cada lado do termo ambíguo onde se procura contexto de segurança
JANELA_ANULA = 60       # caracteres de cada lado onde um contexto que anula invalida a sigla
JANELA_REGIME = 100     # monitoramento de segurança e regime contínuo precisam estar neste intervalo
TAM_TRECHO = (70, 150)  # caracteres antes e depois do primeiro termo, no trecho que justifica

_B0, _B1 = r"(?<![a-z0-9])", r"(?![a-z0-9])"


def _rx(padrao: str) -> re.Pattern:
    return re.compile(_B0 + "(?:" + padrao + ")" + _B1)


# (rótulo mostrado no detalhe, regex sobre o texto normalizado). Ordem = ordem de exibição dos termos.
FORTES: list[tuple[str, re.Pattern]] = [(r, _rx(p)) for r, p in [
    ("Centro de operações de segurança", r"centros?\s+de\s+operac(?:ao|oes)\s+(?:de\s+)?seguranca"),
    ("Security Operations Center", r"security\s+operations?\s+cent(?:er|re)s?"),
    ("Cyber Fusion Center", r"cyber\s*fusion\s*cent(?:er|re)|centro\s+de\s+fusao\s+ciberneti\w+"),
    ("NOC/SOC", r"noc\s*(?:/|e|&|\+)\s*soc|soc\s*(?:/|e|&|\+)\s*noc"),
    ("SOC como serviço", r"socaas|soc\s+as\s+a\s+service|soc\s+como\s+(?:um\s+)?servico"),
    ("SIEM", r"siems?|security\s+information\s+(?:and|&)\s+event\s+management"),
    ("QRadar", r"qradar"),
    ("Splunk Enterprise Security", r"splunk\s+enterprise\s+security"),
    ("Microsoft Sentinel", r"(?:microsoft|azure)\s+sentinel"),
    ("Google Chronicle", r"google\s+chronicle|chronicle\s+siem"),
    ("ArcSight", r"arcsight"),
    ("LogRhythm", r"logrhythm"),
    ("Exabeam", r"exabeam"),
    ("Securonix", r"securonix"),
    ("Cortex XSIAM/XSOAR", r"xsiam|xsoar"),
    ("Wazuh", r"wazuh"),
    ("MSSP", r"mssps?|managed\s+security\s+service\s+providers?"),
    ("Serviços gerenciados de segurança", r"managed\s+security\s+services?|servicos?\s+gerenciados?\s+de\s+seguranca"),
    ("MDR (detecção e resposta gerenciada)", r"managed\s+detection\s+(?:and|&)\s+response|deteccao\s+e\s+resposta\s+gerenciad[ao]s?"),
    ("Orquestração e resposta de segurança (SOAR)", r"security\s+orchestration\w*|orquestracao[\s,]+automacao\s+e\s+resposta"),
    ("Detecção e resposta a incidentes", r"deteccao\s+e\s+resposta\s+(?:a|de|aos|as)\s+(?:incidentes?|ameacas?)"),
    ("Resposta a incidentes de segurança",
     r"resposta\s+(?:a|de|aos)\s+incidentes?\s+(?:de\s+)?(?:seguranca|ciberneticos?|ciberneticas?)"
     r"|tratamento\s+e\s+resposta\s+(?:a|de|aos)\s+incidentes?"),
    ("ETIR", r"etirs?"),
    ("CSIRT", r"csirts?"),
    ("Inteligência de ameaças", r"inteligencia\s+(?:de|em|contra|sobre)\s+ameacas?(?:\s+ciberneticas?)?|(?:cyber\s+)?threat\s+intelligence"),
]]

# Siglas que só contam com contexto: (rótulo, regex da sigla, rótulo mostrado)
SIGLAS = [(r, _rx(p)) for r, p in [
    ("SOC", r"socs?"),
    ("MDR", r"mdr"),
    ("SOAR", r"soar"),
    ("MSS", r"mss"),
]]

# contexto de segurança que habilita a sigla
CTX_SEGURANCA = re.compile(
    r"seguranca|ciberseguranca|ciberneti|cyber|incidente|ameaca|threat|monitoramento|monitoracao|siem|\bxdr\b|\bedr\b|"
    r"24\s*x\s*7|24\s*/\s*7|7\s*x\s*24|24\s*h(?:oras?)?\b|ininterrupt|vulnerabilidade|deteccao|resposta\s+a|"
    r"blue\s+team|firewall|\bnoc\b|csirt|etir|intrusao|invasao|ataque|malware|ransomware|endpoint|forense|forensic"
)

# contexto que anula a sigla (dentro de JANELA_ANULA)
CTX_ANULA = re.compile(
    r"system\s*(?:-|\s)?on\s*(?:-|\s)?(?:a\s+)?chip|chipset|processador|\bcpu\b|\bnpu\b|placa[\s-]*mae|raspberry|"
    r"soc\s*[12](?![0-9a-z])|soc\s+(?:type|report)|service\s+organi[sz]ation\s+control|"
    r"saude\s+ocupacional|medicina\s+do\s+trabalho|seguranca\s+(?:e\s+saude\s+)?do\s+trabalho|seguranca\s+e\s+saude|"
    r"ocupaciona|pcmso|esocial|\baso\b|"
    r"estado\s+de\s+carga|state\s+of\s+charge|bateria|nobreak|"
    r"cartao|taxa\s+de\s+administracao|desenvolvimento\s+regional|contrato\s+de\s+repasse|"
    r"alarme|sirene|campainha|"
    r"vigilancia|patrimonial|portaria|cftv|"
    r"sociedade|associacao|cooperativa|\bltda\b|\bs\s*/\s*a\b"
)

# monitoramento de segurança digital + regime contínuo
_MONITORA = re.compile(r"monitoramento|monitoracao|monitorar|acompanhamento\s+continuo")
_SEG_DIGITAL = re.compile(
    r"seguranca\s+(?:da\s+informacao|cibernetica|digital|de\s+redes?|logica|de\s+ti\b|de\s+tic\b|corporativa)|"
    r"ciberseguranca|ciberneti\w+|incidentes?\s+de\s+seguranca|eventos?\s+de\s+seguranca|ameacas?"
)
_REGIME = re.compile(
    r"24\s*x\s*7(?:\s*x\s*365)?|24\s*/\s*7|7\s*x\s*24|24\s*h(?:oras?)?\b|ininterrupt\w*|vinte\s+e\s+quatro\s+horas|"
    r"7\s+dias\s+(?:por|na)\s+semana|sete\s+dias\s+(?:por|na)\s+semana|\b365\b"
)

# pré-checagem barata (texto ASCII em minúsculas): só passa para a análise completa quem tem alguma pista
_PISTA = re.compile(
    r"soc|siem|security|centro|centros|qradar|splunk|sentinel|arcsight|logrhythm|exabeam|securonix|xsiam|xsoar|wazuh|"
    r"chronicle|mssp|mdr|mss|soar|etir|csirt|deteccao|resposta|inteligencia|threat|gerenciad|managed|fusion|orquestracao|"
    r"monitora|tratamento"
)


def _ascii_minusculo(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii").lower()


def _normalizar(texto: str) -> tuple[str, list[int]]:
    """Sem acento e em minúsculas, mantendo a pontuação e o tamanho dos espaços; devolve também, para cada
    caractere normalizado, a posição do caractere original (para montar o trecho com o texto publicado)."""
    out: list[str] = []
    pos: list[int] = []
    for i, ch in enumerate(texto):
        for c in unicodedata.normalize("NFKD", ch):
            if unicodedata.combining(c):
                continue
            for cc in c.lower():
                out.append(cc)
                pos.append(i)
    return "".join(out), pos


def _janela(n: str, ini: int, fim: int, tam: int) -> str:
    return n[max(0, ini - tam):fim + tam]


def _sigla_valida(rotulo: str, n: str, ini: int, fim: int, original: str, pos: list[int]) -> bool:
    """Contexto de segurança por perto e nenhum contexto que anule a sigla."""
    if not CTX_SEGURANCA.search(_janela(n, ini, fim, JANELA_CONTEXTO).replace(n[ini:fim], " ", 1)):
        return False
    if CTX_ANULA.search(_janela(n, ini, fim, JANELA_ANULA)):
        return False
    bruto = original[pos[ini]:pos[fim - 1] + 1]
    if rotulo == "SOC":
        if bruto.lower() == "soc" and bruto not in ("SOC", "soc", "Soc"):
            return False                                  # "SoC" (system on chip) e outras grafias mistas
        if n[fim:fim + 1] == "." and bruto != "SOC":
            return False                                  # "Soc." = abreviação de Sociedade
        if n[fim:fim + 1] == "." and re.match(r"\.\s*(?:anon|civil|coop|ltda|comercial|industrial|simples|em\s+nome)", n[fim:fim + 30]):
            return False
    return True


def _trecho(original: str, pos: list[int], ini: int, fim: int) -> str:
    a = max(0, pos[ini] - TAM_TRECHO[0])
    b = min(len(original), pos[fim - 1] + 1 + TAM_TRECHO[1])
    t = " ".join(original[a:b].split())
    return ("…" if a > 0 else "") + t + ("…" if b < len(original) else "")


def _monitoramento_seguranca(n: str) -> tuple[int, int] | None:
    """Primeiro trecho com monitoramento + segurança digital + regime contínuo bem próximos."""
    for m in _MONITORA.finditer(n):
        ini = max(0, m.start() - JANELA_REGIME)
        fim = m.end() + JANELA_REGIME
        recorte = n[ini:fim]
        if _SEG_DIGITAL.search(recorte) and _REGIME.search(recorte):
            return m.start(), m.end()
    return None


def detectar_soc(textos: Iterable[str | None]) -> dict:
    """Devolve {"soc": bool, "termos": [rótulos], "trecho": str | None}.

    `textos` são os mesmos textos de `classificar_registro` (cada um avaliado isoladamente, como na base de
    ofertas: o contexto de uma sigla é o texto em que ela aparece)."""
    termos: dict[str, None] = {}
    trecho: str | None = None
    melhor_ordem = 10 ** 9   # o trecho vem do primeiro texto com termo forte; senão, do primeiro com sigla
    for original in textos:
        if not original or not isinstance(original, str):
            continue
        if not _PISTA.search(_ascii_minusculo(original)):
            continue
        n, pos = _normalizar(original)
        achados: list[tuple[int, str, int, int]] = []   # (ordem do rótulo, rótulo, início, fim)
        for ordem, (rotulo, rx) in enumerate(FORTES):
            m = rx.search(n)
            if m:
                achados.append((ordem, rotulo, m.start(), m.end()))
        for rotulo, rx in SIGLAS:
            for m in rx.finditer(n):
                if _sigla_valida(rotulo, n, m.start(), m.end(), original, pos):
                    achados.append((len(FORTES) + 1, rotulo if rotulo != "SOC" else "SOC (sigla, com contexto de segurança)",
                                    m.start(), m.end()))
                    break
        mon = _monitoramento_seguranca(n)
        if mon:
            achados.append((len(FORTES), "Monitoramento de segurança 24x7", mon[0], mon[1]))
        for ordem, rotulo, ini, fim in sorted(achados):
            termos.setdefault(rotulo, None)
        if achados:
            ordem, _rot, ini, fim = min(achados, key=lambda a: (a[0], a[2]))
            if ordem < melhor_ordem:
                melhor_ordem, trecho = ordem, _trecho(original, pos, ini, fim)
    ordem_exibicao = {r: i for i, (r, _) in enumerate(FORTES)}
    lista = sorted(termos, key=lambda r: (ordem_exibicao.get(r, len(FORTES) + 1), r))
    return {"soc": bool(lista), "termos": lista, "trecho": trecho if lista else None}


def tem_soc(*textos: str | None) -> bool:
    """Versão curta para o pré-filtro da coleta (descarta rápido a grande maioria dos registros)."""
    return detectar_soc(textos)["soc"]
