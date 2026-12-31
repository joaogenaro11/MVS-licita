"""Leitura por regras dos planos (PR 3). Base SINTÉTICA: plano fictício e ofertas sintéticas (fixtures)."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from radar.leitura import (LeituraError, analisar_paginas, carregar_regras, paginas_do_pdf, trechos_da_pagina,
                           valor_em_reais)
from radar.ofertas import BaseOfertas

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "ofertas_sinteticas.json"
REGRAS = carregar_regras(ROOT / "config")

# Plano fictício (Órgão Sintético), 3 páginas
PAGINAS = [
    """PLANO DIRETOR DE TECNOLOGIA DA INFORMAÇÃO 2026-2028
Órgão Sintético

Sumário
1 Introdução""",
    """3. Necessidades de TI
• Prioridade: modernização da infraestrutura de rede do edifício-sede, com suporte Cisco 24x7 para os
equipamentos de núcleo.
• Necessidade de garantir a continuidade dos serviços de TI com manutenção de mainframe.
• Renovação de notebooks para a área administrativa.

4. Plano de ações
A aquisição de switches com garantia de 60 meses está prevista para o primeiro trimestre de 2027.
O projeto de rede do novo anexo tem conclusão prevista para 2027.""",
    """5. Plano orçamentário
O orçamento estimado para a contratação de suporte é de R$ 1.250.000,00 por ano.
Os investimentos em segurança da informação somam R$ 3,5 milhões no ciclo do plano.
Texto sem valor nenhum sobre a dotação orçamentária da unidade, apenas para teste.""",
]


@pytest.fixture(scope="module")
def base():
    return BaseOfertas.load(FIXTURE)


def test_trechos_juntam_linhas_e_separam_marcadores():
    t = trechos_da_pagina(PAGINAS[1])
    assert any(x.startswith("Prioridade: modernização da infraestrutura de rede do edifício-sede, com suporte Cisco 24x7")
               for x in t)
    assert "Renovação de notebooks para a área administrativa." in t
    assert not any(x.startswith("•") for x in t)


def test_marcadores_de_fonte_symbol_separam_itens():
    # PDFs gerados no Word trazem marcadores em caracteres de uso privado (ex.: U+F0B7)
    t = trechos_da_pagina("Diretrizes: \uf0b7 Alocar pessoas conforme as prioridades. \uf0b7 Escolher a solução mais adequada a cada problema.")
    assert "Alocar pessoas conforme as prioridades." in t
    assert "Escolher a solução mais adequada a cada problema." in t


def test_valor_em_reais():
    assert valor_em_reais("é de R$ 1.250.000,00 por ano") == 1_250_000
    assert valor_em_reais("somam R$ 3,5 milhões") == 3_500_000
    assert valor_em_reais("R$ 200 mil e R$ 1.000,00") == 200_000
    assert valor_em_reais("sem valor") is None


def test_analise_geral_tem_trecho_e_pagina_em_todo_ponto(base):
    r = analisar_paginas(PAGINAS, REGRAS, 2027, base)
    assert r["metodo"] == "regras" and r["paginas"] == 3 and not r["sem_texto"]
    g = r["geral"]
    for cat, pontos in g.items():
        for p in pontos:
            assert p["trecho"] and isinstance(p["pagina"], int) and 1 <= p["pagina"] <= 3, cat
            # o trecho é literal: está no texto da página (com espaços normalizados)
            assert p["trecho"].strip("…") in " ".join(PAGINAS[p["pagina"] - 1].replace("-\n", "").split()) \
                or p["trecho"].strip("…")[:40] in " ".join(PAGINAS[p["pagina"] - 1].split()), cat
    assert any("modernização da infraestrutura de rede" in p["trecho"] and p["pagina"] == 2 for p in g["prioridade"])
    assert any("aquisição de switches" in p["trecho"] for p in g["iniciativa"])
    prazos = [p["trecho"] for p in g["prazo"]]
    assert len(prazos) == 2 and all("2027" in t for t in prazos)
    # orçamento: só trechos com valor em R$, do maior para o menor
    assert [p["valor"] for p in g["orcamento"]] == [3_500_000, 1_250_000]
    assert not any("sem valor" in p["trecho"] for p in g["orcamento"])
    # a capa e o sumário não viram ponto
    assert not any(p["pagina"] == 1 for pts in g.values() for p in pts)


def test_aderencia_forca_trecho_e_pagina(base):
    r = analisar_paginas(PAGINAS, REGRAS, 2027, base)
    por_id = {a["id"]: a for a in r["aderencia"]}
    cisco = por_id["sint_suporte_cisco"]
    assert cisco["tipo"] == "oferta" and cisco["forca"] == "Forte" and cisco["trechos"][0]["pagina"] == 2
    assert "suporte Cisco" in cisco["trechos"][0]["termos"]
    assert por_id["sint_mainframe"]["forca"] == "Forte"           # termo exato "manutenção de mainframe"
    assert por_id["sint_projeto"]["forca"] == "Forte"
    # "switches" + "garantia" sem oferta específica -> só família (Fraca)
    rede = por_id["networking"]
    assert rede["tipo"] == "familia" and rede["forca"] == "Fraca"
    assert "aquisição de switches" in rede["trechos"][0]["trecho"]
    # ordem: Forte antes de Fraca
    assert [a["forca"] for a in r["aderencia"]] == sorted((a["forca"] for a in r["aderencia"]),
                                                         key={"Forte": 0, "Média": 1, "Fraca": 2}.get)
    # exclusão global ("notebooks") não some, mas não casa nada aqui
    for a in r["aderencia"]:
        for t in a["trechos"]:
            assert t["trecho"] and t["pagina"] in (1, 2, 3)


def test_sem_base_de_ofertas_nao_ha_aderencia():
    r = analisar_paginas(PAGINAS, REGRAS, 2027, None)
    assert r["aderencia"] is None and r["geral"]["prioridade"]


def test_outro_ano_alvo_muda_os_prazos(base):
    r = analisar_paginas(PAGINAS, REGRAS, 2028, base)
    assert r["geral"]["prazo"] == []


def test_pdf_escaneado_ou_vazio_nao_inventa_nada(base):
    r = analisar_paginas(["", "  "], REGRAS, 2027, base)
    assert r["sem_texto"] and all(v == [] for v in r["geral"].values()) and r["aderencia"] == []


def _pdf_minimo(paginas: list[str]) -> bytes:
    """PDF de texto simples (Helvetica), só para o teste de extração."""
    objs = ["<< /Type /Catalog /Pages 2 0 R >>", None, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    kids = []
    for txt in paginas:
        linhas = " ".join(f"({l}) Tj T*" for l in txt.split("\n"))
        stream = f"BT /F1 11 Tf 14 TL 50 780 Td {linhas} ET".encode("latin-1")
        objs.append(f"<< /Length {len(stream)} >>\nstream\n".encode("latin-1") + stream + b"\nendstream")
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents {len(objs)} 0 R "
                    f"/Resources << /Font << /F1 3 0 R >> >> >>")
        kids.append(f"{len(objs)} 0 R")
    objs[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"
    out, offs = bytearray(b"%PDF-1.4\n"), []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += f"{i} 0 obj\n".encode() + (o if isinstance(o, bytes) else o.encode("latin-1")) + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offs)
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


def test_pdf_real_de_texto_e_cli(tmp_path, base):
    pdf = _pdf_minimo(["Capa", "A aquisicao de switches com garantia esta prevista para 2027.\nContratar suporte Cisco 24x7 para o nucleo da rede."])
    paginas = paginas_do_pdf(pdf)
    assert len(paginas) == 2 and "switches" in paginas[1]
    f = tmp_path / "plano.pdf"
    f.write_bytes(pdf)
    saida = subprocess.run([sys.executable, "-m", "radar", "ler-plano", str(f)], capture_output=True, text=True,
                           cwd=ROOT / "collector", check=True).stdout
    r = json.loads(saida)
    assert r["metodo"] == "regras" and r["geral"]["prazo"][0]["pagina"] == 2
    assert any(a["id"] == "sint_suporte_cisco" for a in r["aderencia"])   # base sintética (conftest)


def test_pdf_corrompido_ou_html():
    with pytest.raises(LeituraError, match="outro formato"):
        paginas_do_pdf(b"isto nao e um pdf")
    with pytest.raises(LeituraError, match="página HTML"):
        paginas_do_pdf(b"<!doctype html><html></html>")
    with pytest.raises(LeituraError, match="PDF não lido"):
        paginas_do_pdf(b"%PDF-1.4 quebrado")


# ------------------------------------------------------------------ coleta semanal e export
def _doc(cnpj, tipo, url, sit="encontrado"):
    return {"orgao_cnpj": cnpj, "tipo": tipo, "situacao": sit, "url_oficial": url}


def test_ler_documentos_grava_so_encontrados_e_registra_erros(base):
    from radar.leitura import ler_documentos
    from radar.planos import Bloqueado
    pdf = _pdf_minimo(["Capa", "A aquisicao de switches com garantia esta prevista para 2027 no plano."])

    def baixar(url):
        if "bloq" in url:
            raise Bloqueado("HTTP 403")
        if "html" in url:
            return b"<!doctype html><html></html>"
        return pdf

    docs = [_doc("11111111000111", "PDTI", "https://x.gov.br/pdti.pdf"),
            _doc("22222222000122", "PDTIC", "https://y.gov.br/bloq.pdf"),
            _doc("33333333000133", "PETI", "https://z.gov.br/html.pdf"),
            _doc("44444444000144", "PDTI", None, "nao_localizado"),
            _doc("55555555000155", "PCA", "https://w.gov.br/pca.pdf")]
    linhas, rel = ler_documentos(docs, baixar, REGRAS, 2027, base)
    por = {(l["orgao_cnpj"], l["tipo"]): l for l in linhas}
    assert set(por) == {("11111111000111", "PDTI"), ("22222222000122", "PDTIC"), ("33333333000133", "PETI")}
    ok = por[("11111111000111", "PDTI")]
    assert ok["metodo"] == "regras" and ok["erro"] is None and len(ok["doc_sha256"]) == 64
    assert ok["geral"]["prazo"][0]["pagina"] == 2 and ok["regras_versao"] == "1" and ok["ofertas_versao"] == base.versao
    assert por[("22222222000122", "PDTIC")]["erro"].startswith("Bloqueado: HTTP 403")
    assert "não é PDF" in por[("33333333000133", "PETI")]["erro"]
    assert por[("33333333000133", "PETI")]["geral"] == {}
    # o relatório (vai ao log do Actions) só tem órgão, tipo e contagens: nenhum trecho, nenhuma oferta
    assert all("switches" not in r and "sint_" not in r for r in rel)


def test_ler_documentos_nao_rele_o_mesmo_documento(base):
    from radar.leitura import ler_documentos
    chamadas = []
    pdf = _pdf_minimo(["Projeto de rede previsto para 2027 conforme o cronograma."])
    docs = [_doc("11111111000111", "PDTI", "https://x.gov.br/pdti.pdf")]
    existentes = [{"orgao_cnpj": "11111111000111", "tipo": "PDTI", "doc_url": "https://x.gov.br/pdti.pdf",
                   "ano_alvo": 2027, "regras_versao": "1", "ofertas_versao": base.versao, "erro": None}]
    linhas, rel = ler_documentos(docs, lambda u: chamadas.append(u) or pdf, REGRAS, 2027, base, existentes)
    assert linhas == [] and chamadas == [] and rel == ["11111111000111 PDTI: já lido"]
    # documento novo, regras novas ou erro anterior -> relê
    for mudanca in ({"doc_url": "https://x.gov.br/antigo.pdf"}, {"regras_versao": "0"}, {"erro": "Bloqueado"}):
        linhas, _ = ler_documentos(docs, lambda u: pdf, REGRAS, 2027, base, [{**existentes[0], **mudanca}])
        assert len(linhas) == 1, mudanca


def test_export_leva_a_leitura_ao_documento_certo(tmp_path, monkeypatch):
    from radar.analise import montar_analise
    docs = [{"orgao_cnpj": "11111111000111", "tipo": "PDTI", "situacao": "encontrado", "url_oficial": "https://x/a.pdf",
             "vigencia_inicio": 2026, "vigencia_fim": 2028},
            {"orgao_cnpj": "11111111000111", "tipo": "PETI", "situacao": "encontrado", "url_oficial": "https://x/novo.pdf",
             "vigencia_inicio": 2026, "vigencia_fim": 2029}]
    analises = [{"orgao_cnpj": "11111111000111", "tipo": "PDTI", "doc_url": "https://x/a.pdf", "ano_alvo": 2027,
                 "paginas": 3, "sem_texto": False, "geral": {"prazo": [{"trecho": "t", "pagina": 2}]}, "aderencia": []},
                {"orgao_cnpj": "11111111000111", "tipo": "PETI", "doc_url": "https://x/velho.pdf", "ano_alvo": 2027,
                 "geral": {"prazo": [{"trecho": "antigo", "pagina": 1}]}}]
    out = montar_analise(orgaos_cfg=[{"cnpj": "11111111000111", "nome": "Órgão Sintético"}], territorios=None,
                         docs=docs, registros=[], publicados=[], ano_alvo=2027, analises=analises)
    d = out[0]["docs"]
    assert d["PDTI"]["leitura"]["metodo"] == "regras" and d["PDTI"]["leitura"]["geral"]["prazo"][0]["pagina"] == 2
    assert "leitura" not in d["PETI"]          # a leitura era de outro link: não aparece
    assert "leitura" not in d["PDTIC"]
