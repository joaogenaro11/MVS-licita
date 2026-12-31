"""Coleta semanal dos planos de TI (Análise de Compras, PR 2): PDTI, PDTIC/PTIC e PETI por órgão.

Lê config/planos_ti.yml e, para cada órgão:
  indice     baixa a página-índice e procura links de plano (.pdf/.odt/.docx ou texto do link);
  documento  confere se o arquivo indicado pela pesquisa responde;
  sem_fonte  "Não localizado" (sem plano público); bloqueado: "Coleta bloqueada"; manual: não mexe.

Coleta leve e educada: User-Agent identificado, robots.txt respeitado, pausa por domínio. 401, 403, 429,
tela de captcha ou conexão derrubada param a coleta naquele domínio nesta execução e marcam o órgão como
"bloqueado". Nada é contornado. Captcha embutido numa página que veio completa (formulário de avaliação,
por exemplo) não é bloqueio: só vira aviso no relatório.

Por padrão só valida e imprime (nada é gravado). Com --gravar, grava em public.planos_ti_docs pela chave de
serviço, sem sobrescrever o que um administrador cadastrou à mão. A cópia no Storage só acontece com
RADAR_PLANOS_BUCKET definido (o bucket privado depende do ok do João).
"""
from __future__ import annotations

import hashlib
import re
import time
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Callable
from urllib import robotparser
from urllib.parse import unquote, urljoin, urlparse

import requests
import yaml

EXT_DOC = (".pdf", ".odt", ".docx", ".doc")
CAPTCHA = re.compile(r"g-recaptcha|hcaptcha|cf-challenge|captcha", re.I)
VIGENCIA = re.compile(r"(20\d\d)\s*(?:[-–_/]|\s+a\s+|\s+)\s*(20\d\d)")
BLOQUEIO_HTTP = (401, 403, 429)
# Página com marcador de captcha e menos links que isto = tela de desafio (o conteúdo não veio).
# Decisão do João (28/12/2026): captcha embutido numa página completa não é bloqueio.
LINKS_TELA_DESAFIO = 10


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFD", s or "")
    return "".join(c for c in s if unicodedata.category(c) != "Mn").lower()


def tipo_do_plano(texto: str) -> str | None:
    """PETI/PETIC -> PETI; PDTIC/PTIC/PEDTIC -> PDTIC; PDTI/PDTIS -> PDTI (pelo nome do arquivo ou texto do link)."""
    t = _norm(unquote(texto)).replace("_", " ").replace("-", " ")
    if re.search(r"\bpetic?\b|planejamento estrategico de (ti|tecnologia)|plano estrategico de (ti|tecnologia)", t):
        return "PETI"
    if re.search(r"\b(pdtic|ptic|pedtic)\b|plano diretor de tecnologia da informacao e (comunicacao|comunicacoes)", t):
        return "PDTIC"
    if re.search(r"\b(pdti|pdtis)\b|plano diretor de tecnologia da informacao|plano diretor de ti\b", t):
        return "PDTI"
    return None


def vigencia_do_texto(texto: str) -> tuple[int, int] | None:
    """Período "2025-2027", "2025_2027", "2025 a 2027" no nome ou no texto do link. Só pares plausíveis."""
    for m in VIGENCIA.finditer(unquote(texto or "")):
        ini, fim = int(m.group(1)), int(m.group(2))
        if ini <= fim <= ini + 10:
            return ini, fim
    return None


class _Links(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str]] = []
        self._href: str | None = None
        self._txt: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self._href = dict(attrs).get("href")
            self._txt = []

    def handle_data(self, data):
        if self._href is not None:
            self._txt.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._href is not None:
            self.links.append((self._href, " ".join(" ".join(self._txt).split())))
            self._href = None


def links_de_planos(html: str, base_url: str, regex: str) -> list[dict[str, Any]]:
    """Links de documento (ou de texto que cita plano) que parecem PDTI/PDTIC/PETI, com tipo e vigência."""
    p = _Links()
    p.feed(html or "")
    rx = re.compile(regex, re.I)
    out, vistos = [], set()
    for href, txt in p.links:
        if not href or href.startswith(("#", "mailto:", "javascript:")):
            continue
        url = urljoin(base_url, href)
        if urlparse(url).scheme not in ("http", "https") or url in vistos:
            continue
        nome = unquote(urlparse(url).path.rsplit("/", 1)[-1])
        alvo = f"{txt} {nome}"
        e_doc = nome.lower().endswith(EXT_DOC)
        tipo = tipo_do_plano(alvo)
        if not tipo or not rx.search(_norm(alvo)):
            continue
        vistos.add(url)
        out.append({"url": url, "titulo": (txt or nome)[:300], "tipo": tipo, "vigencia": vigencia_do_texto(alvo),
                    "documento": e_doc})
    return out


def escolher_vigentes(links: list[dict]) -> dict[str, dict]:
    """Por tipo, o documento mais recente (maior fim de vigência; sem vigência fica atrás). Só arquivos."""
    melhor: dict[str, dict] = {}
    for l in links:
        if not l["documento"]:
            continue
        chave = l["vigencia"] or (0, 0)
        atual = melhor.get(l["tipo"])
        if atual is None or (chave[1], chave[0]) > ((atual["vigencia"] or (0, 0))[1], (atual["vigencia"] or (0, 0))[0]):
            melhor[l["tipo"]] = l
    return melhor


class Bloqueado(Exception):
    pass


class NaoDocumento(Exception):
    """O link de documento devolveu uma página HTML (e não um PDF/ODT/DOCX). Não grava."""


def _titulo_html(html: str) -> str:
    m = re.search(r"<title[^>]*>(.*?)</title>", html or "", re.I | re.S)
    return " ".join(m.group(1).split())[:120] if m else "sem título"


def conferir_documento(http: "Educado", url: str, r) -> None:
    """Confere se a resposta é um documento. HTML: tela de desafio vira Bloqueado; outra página, NaoDocumento."""
    ctype = (r.headers.get("content-type") or "").lower()
    inicio = b""
    for chunk in r.iter_content(64 * 1024):
        inicio += chunk
        if len(inicio) >= 200_000 or not ("html" in ctype or inicio.lstrip()[:1] == b"<"):
            break
    if "html" not in ctype and inicio.lstrip()[:1] != b"<":
        return
    html = inicio.decode("utf-8", "replace")
    m = CAPTCHA.search(html)
    host = urlparse(url).netloc
    if m and html.lower().count("<a ") < LINKS_TELA_DESAFIO:
        http.bloqueados[host] = f"captcha no link do documento (marcador '{m.group(0)}', {len(inicio) // 1024} KB)"
        raise Bloqueado(http.bloqueados[host])
    raise NaoDocumento(f"o link devolveu uma página HTML, não o arquivo (título: {_titulo_html(html)})")


@dataclass
class Educado:
    """HTTP leve: UA identificado, robots.txt, pausa por domínio, para o domínio no primeiro bloqueio."""
    user_agent: str
    pausa_s: float = 4.0
    timeout_s: float = 30.0
    session: Any = None
    sleep: Callable[[float], None] = time.sleep
    agora: Callable[[], float] = time.monotonic
    _ultimo: dict[str, float] = field(default_factory=dict)
    _robots: dict[str, robotparser.RobotFileParser | None] = field(default_factory=dict)
    bloqueados: dict[str, str] = field(default_factory=dict)
    avisos: list[str] = field(default_factory=list)

    def __post_init__(self):
        self.session = self.session or requests.Session()

    def _esperar(self, host: str) -> None:
        if host in self._ultimo:
            falta = self.pausa_s - (self.agora() - self._ultimo[host])
            if falta > 0:
                self.sleep(falta)
        self._ultimo[host] = self.agora()

    def _get(self, url: str, **kw):
        host = urlparse(url).netloc
        if host in self.bloqueados:
            raise Bloqueado(self.bloqueados[host])
        self._esperar(host)
        try:
            return self.session.get(url, headers={"User-Agent": self.user_agent}, timeout=self.timeout_s,
                                    allow_redirects=True, **kw)
        except requests.exceptions.ConnectionError as exc:
            # conexão derrubada pelo servidor = recusa; falha de DNS/rede = erro temporário
            if re.search(r"reset|aborted|RemoteDisconnected|refused", str(exc), re.I):
                self.bloqueados[host] = "conexão derrubada pelo servidor"
                raise Bloqueado(self.bloqueados[host]) from exc
            raise

    def permitido(self, url: str) -> bool:
        u = urlparse(url)
        if u.netloc not in self._robots:
            rp = robotparser.RobotFileParser()
            try:
                r = self._get(f"{u.scheme}://{u.netloc}/robots.txt")
                if r.status_code in BLOQUEIO_HTTP:
                    self.bloqueados[u.netloc] = f"HTTP {r.status_code} no robots.txt"
                    raise Bloqueado(self.bloqueados[u.netloc])
                rp.parse(r.text.splitlines() if r.status_code == 200 else [])
            except requests.exceptions.RequestException:
                rp.parse([])
            self._robots[u.netloc] = rp
        return self._robots[u.netloc].can_fetch(self.user_agent, url)

    def buscar(self, url: str, stream: bool = False):
        """GET educado. Bloqueio vira exceção Bloqueado (e o domínio para nesta execução)."""
        host = urlparse(url).netloc
        if not self.permitido(url):
            self.bloqueados[host] = "robots.txt não permite"
            raise Bloqueado(self.bloqueados[host])
        r = self._get(url, stream=stream)
        if r.status_code in BLOQUEIO_HTTP:
            self.bloqueados[host] = f"HTTP {r.status_code}"
            raise Bloqueado(self.bloqueados[host])
        if not stream and "html" in (r.headers.get("content-type") or ""):
            m = CAPTCHA.search(r.text[:200_000])
            if m:
                links = r.text.lower().count("<a ")
                evid = (f"marcador '{m.group(0)}', {len(r.text) // 1024} KB, {links} links, "
                        f"em {urlparse(url).path or '/'}")
                if links < LINKS_TELA_DESAFIO:
                    # tela de desafio: o site não entregou o conteúdo -> bloqueio (não se contorna)
                    self.bloqueados[host] = f"captcha ({evid})"
                    raise Bloqueado(self.bloqueados[host])
                # captcha embutido (ex.: formulário de avaliação) numa página que veio completa: não é bloqueio
                self.avisos.append(f"captcha embutido ignorado: página completa ({evid})")
        return r


def carregar_config(config_dir: Path) -> dict[str, Any]:
    return yaml.safe_load((Path(config_dir) / "planos_ti.yml").read_text(encoding="utf-8")) or {}


def _linha(cnpj: str, tipo: str, situacao: str, agora_iso: str, **kw) -> dict[str, Any]:
    return {"orgao_cnpj": cnpj, "tipo": tipo, "situacao": situacao, "coletado_em": agora_iso, "origem": "coleta", **kw}


def coletar(cfg: dict[str, Any], http: Educado, agora_iso: str | None = None,
            copiar: Callable[[str, str, str, Any], dict] | None = None,
            so_confirmadas: bool = False) -> tuple[list[dict], list[dict]]:
    """Devolve (linhas para planos_ti_docs, relatório por órgão). Tipos: PDTI, PDTIC, PETI.
    so_confirmadas: URL com conf "busca" (🔎) é visitada e relatada, mas não gera linha (para gravar)."""
    agora_iso = agora_iso or datetime.now(timezone.utc).isoformat(timespec="seconds")
    regex = (cfg.get("coleta") or {}).get("regex_links") or "pdti|pdtic|peti"
    linhas: list[dict] = []
    relatorio: list[dict] = []
    for o in cfg.get("orgaos") or []:
        cnpj, modo, url = str(o["cnpj"]), o.get("modo"), o.get("url")
        rel = {"cnpj": cnpj, "nome": o.get("nome"), "modo": modo, "conf": o.get("conf"), "url": url}
        tipos = ("PDTI", "PDTIC", "PETI")
        if modo == "manual" or (modo in ("indice", "documento") and not url):
            rel["resultado"] = "manual: precisa de URL curada (fica Não verificado)"
        elif modo == "sem_fonte":
            linhas += [_linha(cnpj, t, "nao_localizado", agora_iso, observacao=(o.get("nota") or "")[:500] or None) for t in tipos]
            rel["resultado"] = "não localizado (sem plano público na pesquisa)"
        elif modo == "bloqueado":
            linhas += [_linha(cnpj, t, "bloqueado", agora_iso, observacao=(o.get("nota") or "")[:500] or None) for t in tipos]
            rel["resultado"] = "coleta bloqueada (pesquisa)"
        else:
            n_avisos = len(http.avisos)
            try:
                achados = _coletar_orgao(o, http, regex)
            except Bloqueado as exc:
                if not (so_confirmadas and o.get("conf") == "busca"):
                    linhas += [_linha(cnpj, t, "bloqueado", agora_iso, url_indice=url, observacao=str(exc)[:500])
                               for t in tipos]
                rel["resultado"] = f"bloqueado: {exc}"
                relatorio.append(rel)
                continue
            except NaoDocumento as exc:
                rel["resultado"] = f"não é documento: {exc} (não gravado)"
                relatorio.append(rel)
                continue
            except requests.exceptions.RequestException as exc:   # timeout etc.: tenta na próxima semana, não grava
                rel["resultado"] = f"erro temporário: {type(exc).__name__}"
                relatorio.append(rel)
                continue
            if achados is None:
                rel["resultado"] = "erro: resposta inesperada (não gravado)"
                relatorio.append(rel)
                continue
            for t in tipos:
                a = achados.get(t)
                if not a:
                    linhas.append(_linha(cnpj, t, "nao_localizado", agora_iso, url_indice=url if modo == "indice" else None))
                    continue
                vig = a.get("vigencia")
                fonte = "titulo" if vig else None
                if not vig and o.get("vigencia"):
                    vig, fonte = tuple(o["vigencia"]), "manual"
                row = _linha(cnpj, t, "encontrado", agora_iso, url_oficial=a["url"][:1000], titulo=a["titulo"][:300],
                             vigencia_inicio=vig[0] if vig else None, vigencia_fim=vig[1] if vig else None,
                             vigencia_fonte=fonte, url_indice=url if modo == "indice" else None)
                if copiar:
                    row.update(copiar(cnpj, t, a["url"], http))
                linhas.append(row)
            if so_confirmadas and o.get("conf") == "busca":
                linhas = [l for l in linhas if l["orgao_cnpj"] != cnpj]
                rel["nao_gravado"] = "URL não confirmada (🔎): valide e marque conf: ok"
            if len(http.avisos) > n_avisos:
                rel["aviso"] = "; ".join(http.avisos[n_avisos:])
            rel["resultado"] = "ok: " + (", ".join(f"{t} {achados[t].get('vigencia') or 'vigência a conferir'}"
                                                   for t in sorted(achados)) or "nenhum plano no índice")
        relatorio.append(rel)
    return linhas, relatorio


def _coletar_orgao(o: dict, http: Educado, regex: str) -> dict[str, dict] | None:
    url = o["url"]
    if o["modo"] == "documento":
        r = http.buscar(url, stream=True)
        try:
            if r.status_code != 200:
                return {}
            conferir_documento(http, url, r)
        finally:
            r.close()
        nome = unquote(urlparse(url).path.rsplit("/", 1)[-1])
        tipo = tipo_do_plano(nome) or tipo_do_plano(o.get("nota") or "")
        if not tipo:
            return None
        return {tipo: {"url": url, "titulo": nome, "tipo": tipo, "vigencia": vigencia_do_texto(nome), "documento": True}}
    r = http.buscar(url)
    if r.status_code != 200:
        return None if r.status_code >= 500 else {}
    return escolher_vigentes(links_de_planos(r.text, r.url or url, regex))


# ------------------------------------------------------------------ Supabase (só com --gravar)
class DownloadError(RuntimeError):
    pass


def baixar(http: Educado, url: str, max_mb: float) -> bytes:
    """Baixa o documento com a coleta leve; para no limite de tamanho. Bloqueio sobe como Bloqueado."""
    r = http.buscar(url, stream=True)
    try:
        if r.status_code != 200:
            raise DownloadError(f"HTTP {r.status_code}")
        ctype = (r.headers.get("content-type") or "").lower()
        if "html" in ctype:
            raise DownloadError("não é documento: o link devolveu uma página HTML")
        buf = bytearray()
        for chunk in r.iter_content(256 * 1024):
            buf += chunk
            if len(buf) > max_mb * 1024 * 1024:
                raise DownloadError(f"maior que {max_mb:g} MB")
        return bytes(buf)
    finally:
        r.close()


def copiar_para_storage(bucket: str, max_mb: float) -> Callable[[str, str, str, Educado], dict]:
    """Baixa o documento (até max_mb) e guarda no bucket privado. Falha = "cópia não obtida" (só o link)."""
    from .supa import _cfg

    def copiar(cnpj: str, tipo: str, url: str, http: Educado) -> dict:
        try:
            try:
                buf = baixar(http, url, max_mb)
            except DownloadError as exc:
                return {"observacao": f"cópia não obtida: {exc}"}
            h = hashlib.sha256(buf)
            ext = Path(urlparse(url).path).suffix.lower() if Path(urlparse(url).path).suffix.lower() in EXT_DOC else ".pdf"
            path = f"{cnpj}/{tipo}{ext}"
            base, hd = _cfg()
            up = requests.post(f"{base}/storage/v1/object/{bucket}/{path}", data=bytes(buf), timeout=120,
                               headers={**hd, "x-upsert": "true",
                                        "Content-Type": "application/pdf" if ext == ".pdf" else "application/octet-stream"})
            if up.status_code >= 300:
                return {"observacao": f"cópia não obtida: Storage HTTP {up.status_code}"}
            return {"copia_path": path, "copia_sha256": h.hexdigest(),
                    "copia_em": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        except Bloqueado as exc:
            return {"observacao": f"cópia não obtida: {exc}"}
        except requests.exceptions.RequestException as exc:
            return {"observacao": f"cópia não obtida: {type(exc).__name__}"}
    return copiar


def gravar(linhas: list[dict]) -> dict[str, int]:
    """Upsert em planos_ti_docs (órgão + tipo). Não toca no que foi cadastrado à mão."""
    from .supa import _cfg, _check, fetch_planos_docs
    manuais = {(d["orgao_cnpj"], d["tipo"]) for d in fetch_planos_docs() if d.get("origem") == "manual"}
    enviar = [l for l in linhas if (l["orgao_cnpj"], l["tipo"]) not in manuais]
    colunas = ("orgao_cnpj", "tipo", "situacao", "titulo", "vigencia_inicio", "vigencia_fim", "vigencia_fonte",
               "url_oficial", "url_indice", "coletado_em", "origem", "copia_path", "copia_sha256", "copia_em", "observacao")
    enviar = [{k: l.get(k) for k in colunas} for l in enviar]
    if enviar:
        base, h = _cfg()
        r = requests.post(f"{base}/rest/v1/planos_ti_docs", params={"on_conflict": "orgao_cnpj,tipo"},
                          headers={**h, "Prefer": "resolution=merge-duplicates,return=minimal"},
                          json=enviar, timeout=120)
        _check(r, "gravação de planos_ti_docs")
    return {"gravadas": len(enviar), "preservadas_manuais": len(linhas) - len(enviar)}


def resumo_markdown(relatorio: list[dict]) -> str:
    """Tabela para o resumo do Actions (só dados públicos: órgão, URL pública e resultado)."""
    linhas = ["| Órgão | Modo | Conf. | Resultado |", "|---|---|---|---|"]
    for r in relatorio:
        extra = "".join(f" ({r[k]})" for k in ("nao_gravado", "aviso") if r.get(k))
        linhas.append(f"| {r['nome']} | {r['modo']} | {r.get('conf') or ''} | {r['resultado']}{extra} |")
    return "\n".join(linhas)
