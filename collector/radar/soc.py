"""Detector de SOC (Security Operations Center) sobre os textos públicos de um registro.

Serve ao filtro SOC do Radar: marca contratações, atas e itens de PCA que falam de centro de operações de
segurança e serviços afins (SIEM, MDR/MSSP, resposta a incidentes, ETIR/CSIRT, inteligência de ameaças...).

Regras (sem acento e sem diferenciar maiúsculas; palavra inteira):
  * **Termos fortes** bastam sozinhos: nomes por extenso ("centro de operações de segurança", "security
    operations center", "managed security services", "detecção e resposta a incidentes"), ferramentas de SIEM
    (SIEM, QRadar, Splunk Enterprise Security, Microsoft Sentinel...) e siglas sem outro uso (ETIR, CSIRT, MSSP).
  * **Termos condicionais** (precisam de qualificador de segurança digital na mesma frase): "tratamento e resposta a
    incidentes" (defesa civil, trânsito e saúde não contam) e "inteligência de ameaças" (ameaça biológica não conta).
  * **Siglas ambíguas** (SOC, MDR, SOAR, MSS) só contam com **contexto de segurança** por perto (segurança,
    cibernética, incidentes, ameaças, monitoramento, SIEM, 24x7...) e **sem contexto que as anule**:
    "SoC"/system on chip, "Soc." de Sociedade, SOC 2 (relatório de auditoria), saúde ocupacional, "taxa de
    administração (MDR)" de cartão, repasse do MDR (Ministério do Desenvolvimento Regional), alarme...
    MDR, SOAR e MSS só valem na grafia original em maiúsculas ("soar" do verbo não conta).
  * **Serviços gerenciados de segurança** sozinho, em texto que fala de firewall/NGFW e não de SOC, SIEM,
    monitoramento ou resposta a incidentes, não conta: firewall gerenciado puro não é SOC.
  * **Monitoramento de segurança 24x7**: monitoramento + segurança digital (informação, cibernética, incidentes,
    ameaças) + regime contínuo (24x7, 24 horas, ininterrupto) na mesma frase (a janela não cruza . ; | nem parágrafo/item de
    lista). Segurança patrimonial/CFTV não conta.

A marca fica só na classificação privada (Supabase): o branch `data` público não recebe a classificação.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Iterable

MAX_TEXTO = 50_000    # caracteres analisados por texto (o resto é ignorado)
JANELA_CONTEXTO = 120   # caracteres de cada lado do termo ambíguo onde se procura contexto de segurança
JANELA_ANULA = 60       # caracteres de cada lado onde um contexto que anula invalida a sigla
JANELA_REGIME = 100     # monitoramento de segurança e regime contínuo precisam estar neste intervalo
TAM_TRECHO = (70, 150)  # caracteres antes e depois do primeiro termo, no trecho que justifica

_B0, _B1 = r"(?<![a-z0-9])", r"(?![a-z0-9])"


def _rx(padrao: str) -> re.Pattern:
    return re.compile(_B0 + "(?:" + padrao + ")" + _B1)


# (rótulo mostrado no detalhe, regex sobre o texto normalizado). Ordem = ordem de exibição dos termos.
FORTES: list[tuple[str, re.Pattern]] = [(r, _rx(p)) for r, p in [
    ("Centro de operações de segurança", r"centr(?:o|al)s?\s+de\s+operac(?:ao|oes)\s+(?:de\s+)?seguranca"),
    ("Security Operations Center", r"security\s+operations?\s+cent(?:er|re)s?"),
    ("Cyber Fusion Center", r"cyber\s*fusion\s*cent(?:er|re)|centro\s+de\s+fusao\s+ciberneti\w+"),
    ("NOC/SOC", r"noc\s*(?:/|e|&|\+)\s*soc|soc\s*(?:/|e|&|\+)\s*noc"),
    ("SOC como serviço", r"socaas|soc\s+as\s+a\s+service|soc\s+como\s+(?:um\s+)?servico"),
    ("SIEM", r"siems?|security\s+information\s+(?:and|&)\s+event\s+management|"
     r"gerenciamento\s+de\s+(?:eventos\s+e\s+informacoes|informacoes\s+e\s+eventos)\s+de\s+seguranca"),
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
     r"resposta\s+(?:a|de|aos)\s+incidentes?\s+(?:de\s+)?(?:seguranca|ciberneticos?|ciberneticas?)"),
    ("ETIR", r"etirs?"),
    ("CSIRT", r"csirts?"),
    ("Inteligência de ameaças", r"(?:cyber\s+)?threat\s+intelligence|inteligencia\s+(?:de|em|contra|sobre)\s+ameacas?\s+ciberneticas?"),
]]

# Termos que só valem com um qualificador de segurança digital na mesma frase: (rótulo, regex, qualificador).
# Contam sob o mesmo rótulo (e a mesma ordem) do termo forte correspondente.
_QUALIFICA_INCIDENTE = re.compile(
    r"ciber|cyber|seguranca\s+(?:da\s+informacao|digital|logica|de\s+(?:ti|tic|redes?|dados))|"
    r"tecnologia\s+da\s+informacao|computacion|redes?\s+de\s+computadores|\bti\b|\btic\b|\bsic\b|"
    r"\bcsirt\b|\betir\b|\bsoc\b|siem|"
    r"vulnerabilidade|malware|ransomware|intrusao|invasao|phishing|endpoint|firewall"
)
_QUALIFICA_AMEACA = re.compile(
    r"ciber|cyber|seguranca\s+(?:da\s+informacao|digital|logica|de\s+(?:ti|tic|redes?|dados))|"
    r"incidentes?\s+de\s+seguranca(?!\s+publica)|seguranca\s+(?:corporativa|computacional)|"
    r"\bsoc\b|siem|malware|ransomware|phishing|intrusao|invasao|vulnerabilidade|endpoint|firewall|\bedr\b|\bxdr\b|"
    r"ataques?\s+(?:hacker|digitai|a\s+(?:redes?|sistemas?))|\bhackers?\b"
)
# Segurança que não é digital: logo depois de "segurança" (pública, patrimonial, do trânsito, hídrica...). Só anula quando a
# mesma frase não traz um qualificador digital claro ("segurança pública e cibernética" continua valendo).
_FISICA = (r"(?:publica|patrimonial|privada|nacional|penitenciaria|alimentar|hidrica|viaria|"
           r"do\s+transito|no\s+transito|do\s+trabalho|contra\s+incendios?|de\s+barragens?)")
_FISICA_APOS = re.compile(r"\s+" + _FISICA + r"(?![a-z0-9])")
_FISICA_APOS_DE = re.compile(r"\s+de\s+seguranca\s+" + _FISICA + r"(?![a-z0-9])")
_DIGITAL_CLARO = re.compile(
    r"ciber|cyber|seguranca\s+(?:da\s+informacao|digital|logica|de\s+(?:ti|tic|redes?|dados))|"
    r"tecnologia\s+da\s+informacao|\bti\b|\btic\b|siem|redes?\s+de\s+computadores"
)
JANELA_QUALIFICA = 100  # caracteres de cada lado, sem cruzar fim de frase


def _seguranca_digital_na_frase(n: str, ini: int, fim: int) -> bool:
    return bool(_DIGITAL_CLARO.search(_janela_frase(n, ini, fim, JANELA_QUALIFICA)))


def _nao_e_seguranca_fisica(n: str, ini: int, fim: int) -> bool:
    """O termo termina em "segurança": se vier "pública", "patrimonial"... só vale com qualificador digital na frase."""
    return not _FISICA_APOS.match(n, fim) or _seguranca_digital_na_frase(n, ini, fim)


_QUALIFICA_DETECCAO = re.compile(_QUALIFICA_INCIDENTE.pattern + r"|incidentes?\s+de\s+seguranca(?!\s+publica)")


def _deteccao_com_qualificador(n: str, ini: int, fim: int) -> bool:
    """"Detecção e resposta a incidentes" também existe em incêndio e meio ambiente: precisa de segurança digital na frase."""
    return bool(_QUALIFICA_DETECCAO.search(_janela_frase(n, ini, fim, JANELA_QUALIFICA)))


# Termos fortes que só valem se o validador aprovar o trecho (a primeira ocorrência aprovada conta)
VALIDADORES = {
    "Centro de operações de segurança": _nao_e_seguranca_fisica,
    "Resposta a incidentes de segurança": _nao_e_seguranca_fisica,
    "Detecção e resposta a incidentes": _deteccao_com_qualificador,
}

# Posição de cada rótulo na lista de termos fortes (ordem de exibição e de escolha do trecho)
ORDEM_ROTULO = {r: i for i, (r, _) in enumerate(FORTES)}

CONDICIONAIS: list[tuple[str, re.Pattern, re.Pattern]] = [
    ("Resposta a incidentes de segurança",
     _rx(r"tratamento\s+e\s+resposta\s+(?:a|de|aos)\s+incidentes?"), _QUALIFICA_INCIDENTE),
    ("Inteligência de ameaças",
     _rx(r"inteligencia\s+(?:de|em|contra|sobre)\s+ameacas?"), _QUALIFICA_AMEACA),
]

# Siglas que só contam com contexto: (rótulo, regex da sigla)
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
    r"vigilancia|patrimonial|portaria|cftv"
)   # "Soc." de Sociedade é tratado em _sigla_valida (pela grafia e pelo ponto), não por palavras da vizinhança

# siglas que só valem na grafia original em maiúsculas (como SoC): "soar" é verbo, "mdr"/"mss" minúsculos são ruído
SIGLAS_SO_MAIUSCULAS = {"MDR", "SOAR", "MSS"}

# monitoramento de segurança digital + regime contínuo
_MONITORA = re.compile(r"monitoramento|monitoracao|monitorar|acompanhamento\s+continuo")
_SEG_DIGITAL = re.compile(
    r"seguranca\s+(?:da\s+informacao|cibernetica|digital|de\s+redes?|logica|de\s+ti\b|de\s+tic\b|corporativa)|"
    r"ciberseguranca|ciberneti\w+|incidentes?\s+de\s+seguranca(?!\s+publica)|eventos?\s+de\s+seguranca|ameacas?"
)
_SEG_FISICA = re.compile(r"seguranca\s+" + _FISICA + r"(?![a-z0-9])")
_REGIME = re.compile(
    r"24\s*x\s*7(?:\s*x\s*365)?|24\s*/\s*7|7\s*x\s*24|24\s*h(?:oras?)?\b|ininterrupt\w*|vinte\s+e\s+quatro\s+horas|"
    r"7\s+dias\s+(?:por|na)\s+semana|sete\s+dias\s+(?:por|na)\s+semana|\b365\b"
)

# pré-checagem barata (texto ASCII em minúsculas): só passa para a análise completa quem tem alguma pista
_PISTA = re.compile(
    r"soc|siem|security|centro|centros|qradar|splunk|sentinel|arcsight|logrhythm|exabeam|securonix|xsiam|xsoar|wazuh|"
    r"chronicle|mssp|mdr|mss|soar|etir|csirt|deteccao|resposta|inteligencia|threat|gerenciad|managed|fusion|orquestracao|"
    r"monitora|tratamento|central|gerenciamento"
)


def _montar_tabela() -> tuple[dict[int, str], re.Pattern]:
    """Tabela de str.translate que tira o acento mantendo 1 caractere por caractere (então as posições do texto
    normalizado são as do original), e o padrão dos poucos caracteres que não cabem nisso (ligaduras, ½...)."""
    tabela: dict[int, str] = {}
    especiais: list[str] = []
    for cp in range(0x80, 0x10000):
        ch = chr(cp)
        if not ch.isprintable() and not ch.isspace():
            continue
        base = "".join(c for c in unicodedata.normalize("NFKD", ch) if not unicodedata.combining(c)).lower()
        if base == ch:
            continue
        if len(base) == 1:
            tabela[cp] = base
        else:
            especiais.append(re.escape(ch))
    return tabela, re.compile("[" + "".join(especiais) + "]") if especiais else re.compile(r"(?!x)x")


_TABELA, _ESPECIAIS = _montar_tabela()
_NAO_ASCII = re.compile(r"[^\x00-\x7f]+")


def _sem_acento(m: re.Match) -> str:
    return m.group().translate(_TABELA)


def _normalizar(texto: str) -> tuple[str, "range | list[int]"]:
    """Sem acento e em minúsculas, mantendo a pontuação e o tamanho dos espaços; devolve também, para cada
    caractere normalizado, a posição do caractere original (para montar o trecho com o texto publicado).

    Caminho rápido (o normal): o texto inteiro de uma vez, com str.translate/str.lower, em que a posição é a
    identidade (`range`, sem lista). O caminho lento, caractere a caractere, só roda se o texto tiver algum caractere
    que muda de tamanho ao normalizar."""
    if texto.isascii():
        return texto.lower(), range(len(texto))
    if not _ESPECIAIS.search(texto):
        n = _NAO_ASCII.sub(_sem_acento, texto).lower()   # só as sequências com acento passam pela tabela
        if len(n) == len(texto):
            return n, range(len(n))
    return _normalizar_lento(texto)


def _normalizar_lento(texto: str) -> tuple[str, list[int]]:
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


# Fim de frase: . ; | linha em branco (parágrafo) e item de lista (quebra seguida de -, •, * ou numeração). A quebra de
# linha simples NÃO corta: os textos do PNCP vêm quebrados à força em ~70 colunas, no meio da frase.
_FIM_FRASE = re.compile(r"[;|]|\.(?=\s|$)|\r?\n[ \t]*\r?\n|\r?\n[ \t]*(?:[-•*]\s|\d{1,2}\s*[.)]\s)")


def _janela_frase(n: str, ini: int, fim: int, tam: int) -> str:
    """Janela de `tam` caracteres de cada lado, cortada no fim de frase mais próximo de cada lado."""
    a0 = max(0, ini - tam)
    a = a0
    for m in _FIM_FRASE.finditer(n, a0, ini):
        a = m.end()
    b = min(len(n), fim + tam)
    m = _FIM_FRASE.search(n, fim, b)
    return n[a:(m.start() if m else b)]


def _janela(n: str, ini: int, fim: int, tam: int) -> str:
    return n[max(0, ini - tam):fim + tam]


def _sigla_valida(rotulo: str, n: str, ini: int, fim: int, original: str, pos) -> bool:
    """Contexto de segurança por perto e nenhum contexto que anule a sigla."""
    if not CTX_SEGURANCA.search(_janela(n, ini, fim, JANELA_CONTEXTO).replace(n[ini:fim], " ", 1)):
        return False
    if CTX_ANULA.search(_janela(n, ini, fim, JANELA_ANULA)):
        return False
    bruto = original[pos[ini]:pos[fim - 1] + 1]
    if rotulo in SIGLAS_SO_MAIUSCULAS and bruto != bruto.upper():
        return False                                      # "soar" (verbo), "mdr"/"Mss" minúsculos
    if rotulo == "SOC":
        if bruto.lower() == "soc" and bruto not in ("SOC", "soc", "Soc"):
            return False                                  # "SoC" (system on chip) e outras grafias mistas
        if n[fim:fim + 1] == "." and bruto != "SOC":
            return False                                  # "Soc." = abreviação de Sociedade
        if n[fim:fim + 1] == "." and re.match(r"\.\s*(?:anon|civil|coop|ltda|comercial|industrial|simples|em\s+nome)", n[fim:fim + 30]):
            return False
    return True


def _trecho(original: str, pos, ini: int, fim: int) -> str:
    a = max(0, pos[ini] - TAM_TRECHO[0])
    b = min(len(original), pos[fim - 1] + 1 + TAM_TRECHO[1])
    t = " ".join(original[a:b].split())
    return ("…" if a > 0 else "") + t + ("…" if b < len(original) else "")


def _monitoramento_seguranca(n: str) -> tuple[int, int] | None:
    """Primeiro trecho com monitoramento + segurança digital + regime contínuo bem próximos, na mesma frase."""
    for m in _MONITORA.finditer(n):
        recorte = _janela_frase(n, m.start(), m.end(), JANELA_REGIME)
        if _SEG_DIGITAL.search(recorte) and _REGIME.search(recorte):
            if _SEG_FISICA.search(recorte) and not _DIGITAL_CLARO.search(recorte):
                continue          # "centro integrado de segurança pública: monitoramento 24 horas de ameaças"
            return m.start(), m.end()
    return None


_FIREWALL = re.compile(r"firewall|\bngfw\b|\butm\b")
_SINAL_SOC = re.compile(
    r"\bsoc\b|\bsiem\b|monitoramento|monitoracao|monitorar|incidente|"
    r"centro\s+de\s+operac|operations?\s+cent|\bnoc\b|resposta\s+a\s+ameaca|deteccao"
)
_SO_GERENCIADO = {"Serviços gerenciados de segurança", "MSS"}


def _so_firewall_gerenciado(n: str, achados: list[tuple[int, str, int, int]]) -> bool:
    """Firewall gerenciado puro não é SOC: o único termo é "serviços gerenciados de segurança" (ou sua sigla MSS) e o
    texto fala de firewall/NGFW sem SOC, SIEM, monitoramento ou resposta a incidentes."""
    rotulos = {r for _o, r, _i, _f in achados}
    if not rotulos or not rotulos <= _SO_GERENCIADO:
        return False
    return bool(_FIREWALL.search(n)) and not _SINAL_SOC.search(n)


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
        original = original[:MAX_TEXTO]   # texto gigante (edital colado inteiro) não trava a coleta; o resto fica sem análise
        n, pos = _normalizar(original)
        if not _PISTA.search(n):
            continue
        achados: list[tuple[int, str, int, int]] = []   # (ordem do rótulo, rótulo, início, fim)
        for ordem, (rotulo, rx) in enumerate(FORTES):
            valida = VALIDADORES.get(rotulo)
            for m in rx.finditer(n):
                if valida is None or valida(n, m.start(), m.end()):
                    achados.append((ordem, rotulo, m.start(), m.end()))
                    break
        for rotulo, rx, qualifica in CONDICIONAIS:
            for m in rx.finditer(n):
                if _FISICA_APOS_DE.match(n, m.end()) and not _seguranca_digital_na_frase(n, m.start(), m.end()):
                    continue      # "tratamento e resposta a incidentes de segurança pública"
                if qualifica.search(_janela_frase(n, m.start(), m.end(), JANELA_QUALIFICA)):
                    achados.append((ORDEM_ROTULO[rotulo], rotulo, m.start(), m.end()))
                    break
        for rotulo, rx in SIGLAS:
            for m in rx.finditer(n):
                if _sigla_valida(rotulo, n, m.start(), m.end(), original, pos):
                    achados.append((len(FORTES) + 1, rotulo if rotulo != "SOC" else "SOC (sigla, com contexto de segurança)",
                                    m.start(), m.end()))
                    break
        mon = _monitoramento_seguranca(n)
        if mon:
            achados.append((len(FORTES), "Monitoramento de segurança 24x7", mon[0], mon[1]))
        if _so_firewall_gerenciado(n, achados):
            continue
        for _ordem, rotulo, _ini, _fim in sorted(achados):
            termos.setdefault(rotulo, None)
        if achados:
            ordem, _rot, ini, fim = min(achados, key=lambda a: (a[0], a[2]))
            if ordem < melhor_ordem:
                melhor_ordem, trecho = ordem, _trecho(original, pos, ini, fim)
    lista = sorted(termos, key=lambda r: (ORDEM_ROTULO.get(r, len(FORTES) + 1), r))
    return {"soc": bool(lista), "termos": lista, "trecho": trecho if lista else None}
