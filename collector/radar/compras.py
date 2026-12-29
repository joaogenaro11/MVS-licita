"""Histórico de SOC pela API de dados abertos do Compras.gov.br (Análise de Compras, PR 4).

O pré-filtro antigo do Radar descartava contratações só de SOC (sem oferta TLS). Para recuperar esse histórico,
a API pública `dadosabertos.compras.gov.br` permite buscar por trecho do objeto (`objetoCompra`) em
contratações da Lei 14.133 publicadas no PNCP, de todas as esferas (ver docs/pesquisa-fontes-planos-ti.md, 2.3).

Fluxo:
  1. para cada modalidade, janela de datas e termo de busca, lista as contratações cujo objeto cita o termo;
  2. o detector de SOC do Radar (`soc.detectar_soc`) confirma no objeto (a busca é aproximada);
  3. com o número de controle PNCP, busca o registro oficial na API do PNCP e entrega à ingestão normal.

Coleta leve: User-Agent identificado, 1 chamada a cada `pausa_s` segundos; 401/403/429, captcha ou conexão
derrubada param a carga (nada é contornado). O dado é público; a marca de SOC só existe na classificação privada.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, Callable, Iterable, Iterator

import requests

from .soc import detectar_soc

BASE = "https://dadosabertos.compras.gov.br"
ENDPOINT = "/modulo-contratacoes/1_consultarContratacoes_PNCP_14133"
BLOQUEIO_HTTP = (401, 403, 429)
CTRL_RX = re.compile(r"^(\d{14})-\d+-(\d+)/(\d{4})$")

# Trechos procurados no objeto. A API busca por trecho (não por palavra), então as siglas curtas ficam de fora
# ("soc" casaria "associação"); o detector de SOC decide depois, com as regras completas.
TERMOS_PADRAO = [
    "centro de operações de segurança", "centro de operação de segurança", "security operations center",
    "SIEM", "gestão de eventos de segurança", "correlação de eventos", "monitoramento de segurança",
    "resposta a incidentes", "incidentes cibernéticos", "segurança cibernética", "serviços gerenciados de segurança",
    "inteligência de ameaças", "detecção e resposta",
]


class Interrompido(RuntimeError):
    """A API recusou a coleta (bloqueio). A carga para; o que já veio continua valendo."""


@dataclass
class ClienteCompras:
    user_agent: str = "RadarTLS-research/1.0 (+https://github.com/joaogenaro11/MVS-licita)"
    pausa_s: float = 2.5
    timeout_s: float = 60.0
    tentativas: int = 3
    session: Any = None
    sleep: Callable[[float], None] = time.sleep
    agora: Callable[[], float] = time.monotonic
    chamadas: int = 0
    _ultimo: float | None = None

    def __post_init__(self):
        self.session = self.session or requests.Session()

    def _get(self, params: dict[str, Any]) -> dict:
        ultimo_erro: Exception | None = None
        for tentativa in range(1, self.tentativas + 1):
            if self._ultimo is not None:
                falta = self.pausa_s - (self.agora() - self._ultimo)
                if falta > 0:
                    self.sleep(falta)
            self._ultimo = self.agora()
            self.chamadas += 1
            try:
                r = self.session.get(BASE + ENDPOINT, params=params, timeout=self.timeout_s,
                                     headers={"User-Agent": self.user_agent, "Accept": "application/json"})
            except requests.exceptions.ConnectionError as exc:
                if re.search(r"reset|aborted|RemoteDisconnected|refused", str(exc), re.I):
                    raise Interrompido("conexão derrubada pelo servidor") from exc
                ultimo_erro = exc
            except requests.exceptions.Timeout as exc:
                ultimo_erro = exc
            else:
                if r.status_code in BLOQUEIO_HTTP:
                    raise Interrompido(f"HTTP {r.status_code}")
                if r.status_code == 204:
                    return {}
                if r.status_code == 200:
                    ctype = (r.headers.get("content-type") or "").lower()
                    if "json" not in ctype:
                        raise Interrompido(f"resposta não é JSON ({ctype or 'sem content-type'})")
                    return r.json() or {}
                ultimo_erro = RuntimeError(f"HTTP {r.status_code}")
            self.sleep(min(30.0, 5.0 * tentativa))
        raise RuntimeError(f"falha após {self.tentativas} tentativas: {ultimo_erro}")

    def contratacoes(self, ini: date, fim: date, modalidade: int, objeto: str, tam: int = 500,
                     max_paginas: int = 20) -> Iterator[dict]:
        for pagina in range(1, max_paginas + 1):
            d = self._get({"dataPublicacaoPncpInicial": ini.isoformat(), "dataPublicacaoPncpFinal": fim.isoformat(),
                           "codigoModalidade": modalidade, "objetoCompra": objeto, "pagina": pagina,
                           "tamanhoPagina": tam})
            regs = d.get("resultado") if isinstance(d.get("resultado"), list) else d.get("data") or []
            yield from regs
            restantes = d.get("paginasRestantes")
            if not regs or restantes == 0 or (restantes is None and len(regs) < tam):
                return


def janelas(fim: date, meses: int, dias_janela: int = 92) -> list[tuple[date, date]]:
    """Janelas de até `dias_janela` dias cobrindo os últimos `meses` meses (a mais recente primeiro)."""
    inicio = fim - timedelta(days=round(meses * 30.44))
    out, f = [], fim
    while f >= inicio:
        i = max(inicio, f - timedelta(days=dias_janela - 1))
        out.append((i, f))
        f = i - timedelta(days=1)
    return out


def _campo(reg: dict, *nomes: str) -> Any:
    for n in nomes:
        if reg.get(n) not in (None, ""):
            return reg[n]
    return None


def numero_controle(reg: dict) -> str | None:
    v = _campo(reg, "numeroControlePNCP", "numeroControlePncp", "numero_controle_pncp", "idCompraPncp")
    return str(v) if v and CTRL_RX.match(str(v)) else None


def objeto(reg: dict) -> str:
    return str(_campo(reg, "objetoCompra", "objeto", "objeto_compra") or "")


def textos(reg: dict) -> list[str]:
    """Objeto e informação complementar: os mesmos textos que a coleta do PNCP passa ao detector."""
    return [objeto(reg), str(reg.get("informacaoComplementar") or "")]


@dataclass
class ResultadoBusca:
    candidatos: dict[str, dict] = field(default_factory=dict)   # numero de controle -> {objeto, termos, busca}
    por_termo: dict[str, int] = field(default_factory=dict)     # registros devolvidos pela API por termo
    descartados: int = 0                                         # a API achou, o detector não confirmou
    excluidas: int = 0                                           # contratação excluída no PNCP
    sem_controle: int = 0
    interrompido: str | None = None
    chaves_exemplo: list[str] = field(default_factory=list)


def buscar_soc(cliente: ClienteCompras, modalidades: Iterable[int], janelas_: list[tuple[date, date]],
               termos: Iterable[str] = TERMOS_PADRAO, max_chamadas: int | None = None) -> ResultadoBusca:
    """Busca na API e confirma com o detector de SOC. Para no primeiro bloqueio (o parcial continua válido)."""
    res = ResultadoBusca()
    termos = list(termos)
    try:
        for ini, fim in janelas_:
            for mod in modalidades:
                for termo in termos:
                    if max_chamadas is not None and cliente.chamadas >= max_chamadas:
                        res.interrompido = f"limite de {max_chamadas} chamadas"
                        return res
                    for reg in cliente.contratacoes(ini, fim, mod, termo):
                        if not res.chaves_exemplo:
                            res.chaves_exemplo = sorted(reg)[:40]
                        res.por_termo[termo] = res.por_termo.get(termo, 0) + 1
                        ctrl = numero_controle(reg)
                        if not ctrl:
                            res.sem_controle += 1
                            continue
                        if ctrl in res.candidatos:
                            continue
                        if reg.get("contratacaoExcluida") is True:
                            res.excluidas += 1
                            continue
                        s = detectar_soc(textos(reg))
                        if not s["soc"]:
                            res.descartados += 1
                            continue
                        res.candidatos[ctrl] = {"objeto": objeto(reg)[:300], "termos": s["termos"], "busca": termo}
    except Interrompido as exc:
        res.interrompido = str(exc)
    return res


def partes_controle(ctrl: str) -> tuple[str, int, int]:
    """'00394445000101-1-000123/2025' -> (cnpj, ano, sequencial)."""
    m = CTRL_RX.match(ctrl)
    if not m:
        raise ValueError(f"número de controle inválido: {ctrl!r}")
    return m.group(1), int(m.group(3)), int(m.group(2))
