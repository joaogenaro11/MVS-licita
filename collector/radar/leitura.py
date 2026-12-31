"""Leitura por regras dos planos de TI (Análise de Compras, PR 3). Sem IA paga, sem modelo de linguagem.

Entrada: as páginas de texto de um PDTI/PDTIC/PETI (extraídas do PDF com pypdf).
Saída: a análise geral (prioridades, iniciativas, orçamento, prazos do ano-alvo) e a aderência ao portfólio TLS.

Regra de ouro: cada ponto é um TRECHO literal do documento, com a página de onde saiu. Não há resumo nem texto
gerado; sem trecho, o ponto não existe.

As regras da análise geral estão em config/analise_regras.yml (genéricas, públicas). A aderência usa a base de
ofertas PRIVADA (mesmos termos e caminhos da classificação do Radar):
  Forte  termo exato de uma oferta no trecho;
  Média  marca + termo de serviço da oferta no mesmo trecho;
  Fraca  só a família (termo de categoria + termo de serviço), sem oferta específica.
O resultado com aderência é comercial: vai só para o Supabase (atrás do login), nunca para o repositório.
"""
from __future__ import annotations

import io
import re
from pathlib import Path
from typing import Any

import yaml

from .ofertas import BaseOfertas, _achados, _termos, norm

FORCA = {"termo_exato": "Forte", "marca_servico": "Média", "familia": "Fraca"}
ORDEM_FORCA = {"Forte": 0, "Média": 1, "Fraca": 2}
VALOR_RS = re.compile(r"R\$\s?\d{1,3}(?:\.\d{3})*(?:,\d{1,2})?(?:\s?(?:mil|milh(?:ão|ões|ao|oes)|bilh(?:ão|ões|ao|oes)|mi|bi)\b)?",
                      re.I)
MULT = {"mil": 1e3, "mi": 1e6, "milhao": 1e6, "milhoes": 1e6, "bi": 1e9, "bilhao": 1e9, "bilhoes": 1e9}


class LeituraError(RuntimeError):
    pass


# ------------------------------------------------------------------ texto
def paginas_do_pdf(dados: bytes) -> list[str]:
    """Texto de cada página (índice 0 = página 1). PDF escaneado (sem texto) devolve páginas vazias."""
    if not dados.lstrip()[:5].startswith(b"%PDF"):
        tipo = "página HTML" if dados.lstrip()[:1] == b"<" else "outro formato"
        raise LeituraError(f"não é PDF ({tipo})")
    try:
        from pypdf import PdfReader
        leitor = PdfReader(io.BytesIO(dados))
        return [(p.extract_text() or "") for p in leitor.pages]
    except Exception as exc:  # pypdf levanta vários tipos para PDF corrompido/protegido
        raise LeituraError(f"PDF não lido: {type(exc).__name__}") from exc


def trechos_da_pagina(texto: str, max_c: int = 400, min_c: int = 25) -> list[str]:
    """Quebra a página em frases/itens. Junta linhas quebradas pelo PDF; separa por pontuação e marcadores."""
    t = re.sub(r"[\uf000-\uf8ff\u25aa\u25cf\u2022\u25e6\u2023\u2043]", "\n•", texto or "")  # marcadores (inclui os de fonte Symbol)
    t = re.sub(r"-\n(?=\w)", "", t)                          # hifenização no fim da linha
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\n\s*(?=[•●▪◦\-–]\s|\d{1,2}[.)]\s)", "\n\n", t)   # marcadores começam item novo
    t = re.sub(r"(?<!\n)\n(?!\n)", " ", t)                     # quebra simples = mesma frase
    partes = []
    for bloco in re.split(r"\n{2,}", t):
        partes += re.split(r"(?<=[.;!?])\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÇ0-9•●▪◦\-–])", bloco)
    out = []
    for p in partes:
        p = re.sub(r"^[•●▪◦\-–]\s*", "", " ".join(p.split()))
        if len(p) >= min_c:
            out.append(p)
    return out


def _recorte(trecho: str, termo_norm: str, max_c: int) -> str:
    """Corta trecho longo em volta do termo (a normalização preserva o tamanho do texto em quase todos os casos)."""
    if len(trecho) <= max_c:
        return trecho
    pos = max(norm(trecho).find(termo_norm), 0)
    ini = max(0, min(pos - max_c // 3, len(trecho) - max_c))
    s = trecho[ini:ini + max_c]
    return ("…" if ini else "") + s.strip() + ("…" if ini + max_c < len(trecho) else "")


def valor_em_reais(texto: str) -> float | None:
    """Maior valor em R$ citado no trecho (para ordenar; o texto original é o que vale)."""
    melhor = None
    for m in VALOR_RS.finditer(texto):
        bruto = m.group(0)
        num = re.search(r"\d{1,3}(?:\.\d{3})*(?:,\d{1,2})?", bruto).group(0)
        v = float(num.replace(".", "").replace(",", "."))
        suf = norm(bruto[bruto.find(num) + len(num):]).strip()
        v *= MULT.get(suf, 1)
        melhor = v if melhor is None or v > melhor else melhor
    return melhor


# ------------------------------------------------------------------ regras
def carregar_regras(config_dir: Path) -> dict[str, Any]:
    return yaml.safe_load((Path(config_dir) / "analise_regras.yml").read_text(encoding="utf-8"))


def analisar_paginas(paginas: list[str], regras: dict[str, Any], ano_alvo: int,
                     ofertas: BaseOfertas | None = None) -> dict[str, Any]:
    """Análise geral + aderência. Cada ponto: trecho literal + página (1 = primeira)."""
    cfg_t = regras.get("trecho") or {}
    max_c, min_c = int(cfg_t.get("max_caracteres", 400)), int(cfg_t.get("min_caracteres", 25))
    cats = {k: {**v, "_g": _termos(v.get("gatilhos")), "_r": _termos(v.get("reforcos"))}
            for k, v in (regras.get("categorias") or {}).items()}
    ano_rx = re.compile(rf"\b{int(ano_alvo)}\b")

    geral: dict[str, list[dict]] = {k: [] for k in cats}
    aderencia: dict[str, dict] = {}
    vistos: set[tuple[str, str]] = set()
    paginas_com_texto = 0
    for i, texto in enumerate(paginas):
        if (texto or "").strip():
            paginas_com_texto += 1
        for tr in trechos_da_pagina(texto, 10_000, min_c):
            tn = norm(tr)
            for k, c in cats.items():
                if c.get("exige_ano_alvo"):
                    if not ano_rx.search(tr):
                        continue
                    gat = [str(ano_alvo)]
                else:
                    gat = _achados(c["_g"], tn)
                    if not gat:
                        continue
                valor = valor_em_reais(tr)
                if c.get("exige_valor") and valor is None:
                    continue
                ref = _achados(c["_r"], tn)
                if c.get("exige_reforco") and not ref:
                    continue
                recorte = _recorte(tr, norm(gat[0]), max_c)
                if (k, recorte) in vistos:
                    continue
                vistos.add((k, recorte))
                ponto = {"trecho": recorte, "pagina": i + 1, "termos": list(dict.fromkeys(gat + ref)),
                         "pontos": len(set(gat)) + len(set(ref)) + (2 if ano_rx.search(tr) else 0)}
                if valor is not None:
                    ponto["valor"] = valor
                geral[k].append(ponto)
            if ofertas:
                _aderencia_do_trecho(ofertas, tr, tn, i + 1, max_c, aderencia)

    for k, c in cats.items():
        chave = (lambda p: (-(p.get("valor") or 0), p["pagina"])) if k == "orcamento" else \
                (lambda p: (-p["pontos"], p["pagina"]))
        geral[k] = sorted(geral[k], key=chave)[: int(c.get("max", 12))]
        for p in geral[k]:
            p.pop("pontos", None)

    ader = sorted(aderencia.values(), key=lambda a: (ORDEM_FORCA[a["forca"]], -len(a["trechos"]), a["nome"]))
    for a in ader:
        a["trechos"] = sorted(a["trechos"], key=lambda t: (ORDEM_FORCA[t["forca"]], t["pagina"]))[:5]
    return {
        "ano_alvo": int(ano_alvo),
        "metodo": "regras",                 # nunca "IA": a leitura é por termos, com trecho e página
        "paginas": len(paginas),
        "paginas_com_texto": paginas_com_texto,
        "sem_texto": paginas_com_texto == 0,  # PDF escaneado: não há o que ler (sem OCR)
        "geral": geral,
        "aderencia": ader if ofertas else None,
    }


def _aderencia_do_trecho(base: BaseOfertas, tr: str, tn: str, pagina: int, max_c: int, acc: dict) -> None:
    falso = bool(_achados(base.exclusoes_globais, tn))
    casadas = base._casar_ofertas([tn])
    for oid, c in casadas.items():
        _acumular(acc, ("oferta", oid), c["nome_pt"], c.get("familia"), FORCA[c["via"]], tr, c["termos"], pagina,
                  max_c, falso)
    if not casadas:                           # mesmo critério da classificação: família só sem oferta
        for fid, f in base._casar_familias([tn]).items():
            _acumular(acc, ("familia", fid), f["nome"], fid, FORCA["familia"], tr, f["termos"], pagina, max_c, falso)


def _acumular(acc, chave, nome, familia, forca, tr, termos, pagina, max_c, falso) -> None:
    a = acc.setdefault(chave, {"tipo": chave[0], "id": chave[1], "nome": nome, "familia": familia,
                               "forca": forca, "trechos": []})
    if ORDEM_FORCA[forca] < ORDEM_FORCA[a["forca"]]:
        a["forca"] = forca
    recorte = _recorte(tr, norm(termos[0]) if termos else "", max_c)
    if any(t["trecho"] == recorte for t in a["trechos"]):
        return
    item = {"trecho": recorte, "pagina": pagina, "forca": forca, "termos": termos}
    if falso:
        item["possivel_falso_positivo"] = True
    a["trechos"].append(item)


# ------------------------------------------------------------------ coleta semanal (só com --gravar)
def precisa_ler(doc: dict, existente: dict | None, ano_alvo: int, regras_versao: str, ofertas_versao: str) -> bool:
    """Relê quando o documento, o ano-alvo, as regras ou a base de ofertas mudaram (ou a leitura anterior falhou)."""
    if not existente:
        return True
    return (existente.get("doc_url") != doc.get("url_oficial") or existente.get("ano_alvo") != ano_alvo
            or (existente.get("regras_versao") or "") != regras_versao
            or (existente.get("ofertas_versao") or "") != ofertas_versao or bool(existente.get("erro")))


def ler_documentos(docs: list[dict], baixar_fn, regras: dict, ano_alvo: int, ofertas: BaseOfertas | None,
                   existentes: list[dict] | None = None) -> tuple[list[dict], list[str]]:
    """Lê os planos encontrados (PDTI/PDTIC/PETI) e devolve as linhas de planos_ti_analises + o relatório.

    baixar_fn(url) -> bytes (coleta leve; pode levantar Bloqueado/DownloadError)."""
    import hashlib
    regras_versao = str(regras.get("versao") or "")
    ofertas_versao = (ofertas.versao if ofertas else "")[:64]
    ja = {(e["orgao_cnpj"], e["tipo"]): e for e in existentes or []}
    linhas, rel = [], []
    for d in docs:
        if d.get("situacao") != "encontrado" or d.get("tipo") not in ("PDTI", "PDTIC", "PETI") or not d.get("url_oficial"):
            continue
        chave = (d["orgao_cnpj"], d["tipo"])
        if not precisa_ler(d, ja.get(chave), ano_alvo, regras_versao, ofertas_versao):
            rel.append(f"{chave[0]} {chave[1]}: já lido")
            continue
        from datetime import datetime, timezone
        base = {"orgao_cnpj": d["orgao_cnpj"], "tipo": d["tipo"], "doc_url": d["url_oficial"], "ano_alvo": ano_alvo,
                "analisado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "metodo": "regras", "regras_versao": regras_versao, "ofertas_versao": ofertas_versao or None}
        try:
            dados = baixar_fn(d["url_oficial"])
            res = analisar_paginas(paginas_do_pdf(dados), regras, ano_alvo, ofertas)
        except Exception as exc:  # noqa: BLE001 — bloqueio, HTML, PDF quebrado: grava o erro, sem pontos
            linhas.append({**base, "doc_sha256": None, "paginas": None, "paginas_com_texto": None, "sem_texto": False,
                           "geral": {}, "aderencia": None, "erro": f"{type(exc).__name__}: {exc}"[:500]})
            rel.append(f"{chave[0]} {chave[1]}: erro ({exc})")
            continue
        linhas.append({**base, "doc_sha256": hashlib.sha256(dados).hexdigest(), "paginas": res["paginas"],
                       "paginas_com_texto": res["paginas_com_texto"], "sem_texto": res["sem_texto"],
                       "geral": res["geral"], "aderencia": res["aderencia"], "erro": None})
        n = sum(len(v) for v in res["geral"].values())
        rel.append(f"{chave[0]} {chave[1]}: {res['paginas']} páginas, {n} pontos"
                   + (", sem texto (PDF escaneado)" if res["sem_texto"] else ""))
    return linhas, rel
