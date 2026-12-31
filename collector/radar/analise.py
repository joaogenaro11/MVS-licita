"""Análise de Compras (PR 1): base por órgão para preparar o ano-alvo (2027).

Monta, para cada órgão do universo, o vendedor dono, a situação de cada documento de planejamento de TI
(PCA, PDTI, PDTIC/PTIC, PETI) e o que o Radar já tem dele. O resultado contém o território comercial:
vai só ao Supabase (radar_export, nome 'analise', leitura só com login), nunca à branch `data` nem ao
GitHub Pages.

Universo: contas da carteira com CNPJ (territórios) + órgãos de config/orgaos_relevantes.yml.

Situação de cada documento (nada é inventado):
  encontrado      a coleta (ou o admin) achou o documento e a vigência cobre o ano-alvo, ou não foi lida
                  ("vigência a conferir")
  vencido         achado, mas a vigência termina antes do ano-alvo
  nao_localizado  a coleta procurou e não achou
  bloqueado       o site recusou a coleta (captcha, 403, robots.txt): fica manual
  nao_verificado  o órgão ainda não entrou numa rodada de coleta
PCA do ano-alvo também conta como encontrado quando o Radar já coletou itens dele no PNCP (fonte 'pncp').
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Iterable

import yaml

from .comercial import BaseTerritorios

TIPOS = ("PCA", "PDTI", "PDTIC", "PETI")
SITUACOES = ("encontrado", "vencido", "nao_localizado", "bloqueado", "nao_verificado")
ESTAGIOS_ABERTOS = ("propostas_abertas", "publicada")


def carregar_docs() -> tuple[list[dict], str]:
    """Linhas de public.planos_ti_docs. Teste/local: RADAR_PLANOS_DOCS_FILE (JSON com a lista)."""
    fp = os.environ.get("RADAR_PLANOS_DOCS_FILE", "").strip()
    if fp:
        return json.loads(Path(fp).read_text(encoding="utf-8")), fp
    if os.environ.get("SUPABASE_URL") and os.environ.get("SUPABASE_SERVICE_ROLE_KEY"):
        from .supa import fetch_planos_docs
        return fetch_planos_docs(), "supabase:planos_ti_docs"
    return [], ""


def carregar_analises() -> list[dict]:
    """Linhas de public.planos_ti_analises. Teste/local: RADAR_PLANOS_ANALISES_FILE (JSON com a lista)."""
    fp = os.environ.get("RADAR_PLANOS_ANALISES_FILE", "").strip()
    if fp:
        return json.loads(Path(fp).read_text(encoding="utf-8"))
    if os.environ.get("SUPABASE_URL") and os.environ.get("SUPABASE_SERVICE_ROLE_KEY"):
        from .supa import fetch_planos_analises
        return fetch_planos_analises()
    return []


def leitura_do_doc(doc: dict, analise: dict | None) -> dict | None:
    """Leitura por regras ligada ao documento exibido (só vale se foi feita sobre o mesmo link)."""
    if not analise or doc.get("situacao") not in ("encontrado", "vencido") or analise.get("doc_url") != doc.get("url"):
        return None
    return {"metodo": "regras", "analisado_em": analise.get("analisado_em"), "ano_alvo": analise.get("ano_alvo"),
            "paginas": analise.get("paginas"), "sem_texto": bool(analise.get("sem_texto")), "erro": analise.get("erro"),
            "geral": analise.get("geral") or {}, "aderencia": analise.get("aderencia")}


def carregar_orgaos(config_dir: Path) -> list[dict]:
    p = Path(config_dir) / "orgaos_relevantes.yml"
    if not p.exists():
        return []
    return list((yaml.safe_load(p.read_text(encoding="utf-8")) or {}).get("orgaos") or [])


def situacao_doc(row: dict | None, ano_alvo: int) -> dict[str, Any]:
    """Situação exibida de um documento a partir da linha gravada (ou da falta dela)."""
    if not row:
        return {"situacao": "nao_verificado"}
    sit = row.get("situacao")
    out: dict[str, Any] = {
        "situacao": sit if sit in ("encontrado", "nao_localizado", "bloqueado") else "nao_verificado",
        "origem": row.get("origem"),
        "coletado_em": row.get("coletado_em"),
    }
    if sit == "encontrado":
        ini, fim = row.get("vigencia_inicio"), row.get("vigencia_fim")
        out.update({"titulo": row.get("titulo"), "url": row.get("url_oficial"), "vigencia": [ini, fim],
                    "vigencia_fonte": row.get("vigencia_fonte"), "copia": bool(row.get("copia_path")),
                    "copia_em": row.get("copia_em")})
        if fim and int(fim) < ano_alvo:
            out["situacao"] = "vencido"
            out["novo_ciclo_esperado"] = int(fim) == ano_alvo - 1   # ciclo acabou no ano anterior ao alvo
        elif not fim:
            out["vigencia_a_conferir"] = True
    elif sit in ("nao_localizado", "bloqueado"):
        out["url_indice"] = row.get("url_indice")
        out["observacao"] = row.get("observacao")
    if row.get("origem") == "manual":
        out["cadastrado_em"] = row.get("cadastrado_em")
    return out


def _tls(r: dict) -> bool:
    c = r.get("classificacao") or {}
    return bool(c.get("tls")) and not c.get("so_soc")


SOC_EVIDENCIAS = 5   # compras de SOC mais recentes mostradas por órgão


def _historico_soc(registros: Iterable[dict], universo: dict, ano_alvo: int) -> dict[str, dict]:
    """Quem já comprou SOC: compras (contratação, ata, contrato) de toda a base histórica, inclusive as vencidas,
    e itens de SOC no PCA do ano-alvo. Só conta o que tem trecho (o detector devolve o trecho que justifica)."""
    out: dict[str, dict] = {}
    for r in registros:
        c = r.get("classificacao") or {}
        cnpj = (r.get("orgao") or {}).get("cnpj")
        if not c.get("soc") or not c.get("soc_trecho") or cnpj not in universo:
            continue
        s = out.setdefault(cnpj, {"compras": 0, "pca_ano_alvo": 0, "ultima": None, "evidencias": []})
        if r.get("tipo") == "pca":
            if str(r.get("ano")) == str(ano_alvo):
                s["pca_ano_alvo"] += 1
            continue
        data = (r.get("data_publicacao") or r.get("data_assinatura") or "")[:10] or None
        s["compras"] += 1
        if data and (s["ultima"] is None or data > s["ultima"]):
            s["ultima"] = data
        s["evidencias"].append({"id": r.get("id"), "tipo": r.get("tipo"), "data": data,
                                "objeto": (r.get("objeto") or "")[:200], "trecho": c["soc_trecho"],
                                "termos": list(c.get("soc_termos") or [])[:5],
                                "link": (r.get("links") or {}).get("pncp")})
    for s in out.values():
        s["evidencias"].sort(key=lambda e: e["data"] or "", reverse=True)
        del s["evidencias"][SOC_EVIDENCIAS:]
    return out


def montar_analise(*, orgaos_cfg: Iterable[dict], territorios: BaseTerritorios | None, docs: Iterable[dict],
                   registros: Iterable[dict], publicados: Iterable[dict], ano_alvo: int,
                   analises: Iterable[dict] = ()) -> list[dict]:
    """Uma linha por órgão (CNPJ).

    registros: toda a base coletada, já classificada (dá nome, UF, o PCA do ano-alvo e o histórico de SOC);
    publicados: o que está no site
    (oportunidades e atas TLS que não venceram), para a contagem "No Radar"."""
    universo: dict[str, dict[str, Any]] = {}
    for o in orgaos_cfg:
        cnpj = str(o.get("cnpj") or "")
        if len(cnpj) == 14 and cnpj.isdigit():
            u = universo.setdefault(cnpj, {"nome": None, "uf": None, "grupos": [], "na_carteira": False})
            u["nome"] = u["nome"] or o.get("nome")
            if o.get("grupo") and o["grupo"] not in u["grupos"]:
                u["grupos"].append(o["grupo"])
    if territorios:
        for c in territorios.contas:
            for cnpj in c.get("cnpjs") or []:
                if len(cnpj) != 14:
                    continue
                u = universo.setdefault(cnpj, {"nome": None, "uf": None, "grupos": [], "na_carteira": False})
                u["na_carteira"] = True
                u["uf"] = u["uf"] or c.get("uf")
                u.setdefault("nome_carteira", (c.get("nomes") or [None])[0])

    nome_pncp: dict[str, str] = {}
    uf_cont: dict[str, dict[str, int]] = {}
    pca_alvo: dict[str, int] = {}
    for r in registros:
        org = r.get("orgao") or {}
        cnpj = org.get("cnpj")
        if not cnpj or cnpj not in universo:
            continue
        if org.get("nome") and cnpj not in nome_pncp:
            nome_pncp[cnpj] = org["nome"]
        uf = (r.get("unidade") or {}).get("uf")
        if uf:
            uf_cont.setdefault(cnpj, {})[uf] = uf_cont.setdefault(cnpj, {}).get(uf, 0) + 1
        if r.get("tipo") == "pca" and str(r.get("ano")) == str(ano_alvo):
            pca_alvo[cnpj] = pca_alvo.get(cnpj, 0) + 1

    soc = _historico_soc(registros, universo, ano_alvo)

    no_radar: dict[str, dict[str, int]] = {}
    for r in publicados:
        cnpj = (r.get("orgao") or {}).get("cnpj")
        if cnpj not in universo or not _tls(r):
            continue
        n = no_radar.setdefault(cnpj, {"pca_itens": 0, "oportunidades_abertas": 0, "atas_vigentes": 0})
        t = r.get("tipo")
        if t == "pca" and str(r.get("ano")) == str(ano_alvo):
            n["pca_itens"] += 1
        elif t == "contratacao" and r.get("estagio") in ESTAGIOS_ABERTOS:
            n["oportunidades_abertas"] += 1
        elif t == "ata":
            n["atas_vigentes"] += 1

    por_doc: dict[tuple[str, str], dict] = {}
    for d in docs:
        if d.get("tipo") in TIPOS and d.get("orgao_cnpj") in universo:
            por_doc[(d["orgao_cnpj"], d["tipo"])] = d

    por_analise = {(a.get("orgao_cnpj"), a.get("tipo")): a for a in analises}

    out = []
    for cnpj, u in universo.items():
        uf = u["uf"] or (max(uf_cont[cnpj], key=lambda k: (uf_cont[cnpj][k], k)) if cnpj in uf_cont else None)
        nome = nome_pncp.get(cnpj) or u["nome"] or u.get("nome_carteira") or cnpj
        vendedor, via = None, None
        if territorios:
            t = territorios.territorio({"orgao": {"cnpj": cnpj, "nome": nome}, "unidade": {"uf": uf}})
            if t and t.get("bsb"):
                vendedor, via = t["bsb"], ("uf" if t.get("via") == "uf" else "conta")
        docs_org = {tipo: situacao_doc(por_doc.get((cnpj, tipo)), ano_alvo) for tipo in TIPOS}
        for tipo, dd in docs_org.items():
            lida = leitura_do_doc(dd, por_analise.get((cnpj, tipo)))
            if lida:
                dd["leitura"] = lida
        if docs_org["PCA"]["situacao"] in ("nao_verificado", "nao_localizado") and pca_alvo.get(cnpj):
            docs_org["PCA"] = {"situacao": "encontrado", "origem": "pncp", "vigencia": [ano_alvo, ano_alvo],
                               "itens_ti_coletados": pca_alvo[cnpj]}
        out.append({"cnpj": cnpj, "nome": nome, "uf": uf, "vendedor": vendedor, "via": via,
                    "grupos": u["grupos"], "na_carteira": u["na_carteira"], "docs": docs_org,
                    "no_radar": no_radar.get(cnpj, {"pca_itens": 0, "oportunidades_abertas": 0, "atas_vigentes": 0}),
                    "soc": soc.get(cnpj, {"compras": 0, "pca_ano_alvo": 0, "ultima": None, "evidencias": []})})
    out.sort(key=lambda o: (o["vendedor"] is None, o["vendedor"] or "", o["uf"] or "", o["nome"]))
    return out
