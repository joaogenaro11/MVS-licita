// Análise de Compras (PR 1): lógica sobre a base por órgão gerada pelo coletor (radar_export, nome 'analise').
// Sem tela ainda: a interface entra depois da aprovação no Figma. Nada aqui inventa documento:
// cada órgão traz a situação de PCA, PDTI, PDTIC/PTIC e PETI como a coleta (ou o admin) registrou.

export const TIPOS_DOC = ['PCA', 'PDTI', 'PDTIC', 'PETI']
export const ROTULO_DOC = { PCA: 'PCA', PDTI: 'PDTI', PDTIC: 'PDTIC / PTIC', PETI: 'PETI' }
export const SITUACAO = {
  encontrado: { label: 'Encontrado' },
  vencido: { label: 'Vencido', dica: (ano) => `vigência termina antes de ${ano}` },
  nao_localizado: { label: 'Não localizado', dica: () => 'a coleta procurou e não achou' },
  bloqueado: { label: 'Coleta bloqueada', dica: () => 'o site recusa coleta automática; cadastro manual' },
  nao_verificado: { label: 'Não verificado', dica: () => 'ainda fora da rodada de coleta' },
}
export const SEM_DONO = '(SEM DONO)'

/** Plano de TI (PDTI ou PDTIC/PTIC) que cobre o ano-alvo. */
export const temPlanoVigente = (o) => ['PDTI', 'PDTIC'].some((t) => o.docs?.[t]?.situacao === 'encontrado')
export const temPCA = (o) => o.docs?.PCA?.situacao === 'encontrado'
export const verificado = (o) => TIPOS_DOC.some((t) => (o.docs?.[t]?.situacao || 'nao_verificado') !== 'nao_verificado')
export const novoCicloEsperado = (o) => TIPOS_DOC.some((t) => o.docs?.[t]?.novo_ciclo_esperado)
export const vendedorDe = (o) => o.vendedor || SEM_DONO
/** Já comprou SOC (compra com trecho na base histórica) ou tem item de SOC no PCA do ano-alvo. */
export const comprouSOC = (o) => (o.soc?.compras || 0) > 0
export const planejaSOC = (o) => (o.soc?.pca_ano_alvo || 0) > 0

function vazio() {
  return { orgaos: 0, verificados: 0, plano_vigente: 0, pca: 0, docs_encontrados: 0, docs_vencidos: 0, novo_ciclo: 0,
    comprou_soc: 0, planeja_soc: 0 }
}
function somar(acc, o) {
  acc.orgaos += 1
  if (verificado(o)) acc.verificados += 1
  if (temPlanoVigente(o)) acc.plano_vigente += 1
  if (temPCA(o)) acc.pca += 1
  if (novoCicloEsperado(o)) acc.novo_ciclo += 1
  if (comprouSOC(o)) acc.comprou_soc += 1
  if (planejaSOC(o)) acc.planeja_soc += 1
  for (const t of TIPOS_DOC) {
    const s = o.docs?.[t]?.situacao
    if (s === 'encontrado') acc.docs_encontrados += 1
    else if (s === 'vencido') acc.docs_vencidos += 1
  }
  return acc
}

/** Totais gerais (indicadores do topo da entrada). */
export const resumoGeral = (orgaos) => orgaos.reduce(somar, vazio())

/** Visão por vendedor: uma linha por vendedor, (SEM DONO) por último; via_uf conta os órgãos atribuídos pela UF. */
export function resumoPorVendedor(orgaos) {
  const m = new Map()
  for (const o of orgaos) {
    const k = vendedorDe(o)
    const acc = m.get(k) || { vendedor: k, ...vazio(), via_uf: 0 }
    somar(acc, o)
    if (o.via === 'uf') acc.via_uf += 1
    m.set(k, acc)
  }
  return [...m.values()].sort((a, b) => (a.vendedor === SEM_DONO) - (b.vendedor === SEM_DONO) || b.orgaos - a.orgaos || a.vendedor.localeCompare(b.vendedor))
}

/** Visão por território: uma linha por UF, com o vendedor que tem mais órgãos nela e os demais. */
export function resumoPorUF(orgaos) {
  const m = new Map()
  for (const o of orgaos) {
    const k = o.uf || '—'
    const acc = m.get(k) || { uf: k, ...vazio(), _v: {} }
    somar(acc, o)
    const v = vendedorDe(o)
    acc._v[v] = (acc._v[v] || 0) + 1
    m.set(k, acc)
  }
  return [...m.values()].map(({ _v, ...acc }) => {
    const ord = Object.entries(_v).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
    return { ...acc, vendedor: ord[0][0], outros: ord.slice(1).map(([v, n]) => ({ vendedor: v, orgaos: n })) }
  }).sort((a, b) => (a.uf === '—') - (b.uf === '—') || a.uf.localeCompare(b.uf))
}

const norm = (s) => (s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()

/** Lista de órgãos filtrada (AC-2). f = { q, vendedor, uf, tipo, situacao, carteira, soc }. */
export function filtrarOrgaos(orgaos, f = {}) {
  const q = norm(f.q).trim()
  const qDig = (f.q || '').replace(/\D/g, '')
  return orgaos.filter((o) => {
    if (q && !norm(o.nome).includes(q) && !(qDig.length >= 4 && o.cnpj.includes(qDig))) return false
    if (f.vendedor && vendedorDe(o) !== f.vendedor) return false
    if (f.uf && (o.uf || '—') !== f.uf) return false
    if (f.carteira && !o.na_carteira) return false
    if (f.soc && !comprouSOC(o) && !planejaSOC(o)) return false
    if (f.situacao) {
      const tipos = f.tipo ? [f.tipo] : TIPOS_DOC
      if (!tipos.some((t) => (o.docs?.[t]?.situacao || 'nao_verificado') === f.situacao)) return false
    }
    return true
  })
}

/** Texto curto da vigência: "2025–2027", "a conferir" ou "—". */
export function vigenciaTexto(d) {
  if (!d || !['encontrado', 'vencido'].includes(d.situacao)) return '—'
  const [ini, fim] = d.vigencia || []
  if (!fim) return 'a conferir'
  return ini && ini !== fim ? `${ini}–${fim}` : String(fim)
}

// ------------------------------------------------------------------ tela (página do órgão)
/** Categorias da Análise geral, na ordem da tela (mesmas chaves de config/analise_regras.yml). */
export const CATEGORIAS = [
  { key: 'prioridade', label: 'Prioridades de TI' },
  { key: 'iniciativa', label: 'Iniciativas' },
  { key: 'orcamento', label: 'Orçamento' },
  { key: 'prazo', label: (ano) => `Prazos para ${ano}` },
]
export const ORDEM_FORCA = { Forte: 0, 'Média': 1, Fraca: 2 }
const PLANOS = ['PDTIC', 'PDTI', 'PETI']

/** Rótulo curto do documento: "PDTIC 2025–2027". */
export function rotuloDoc(tipo, d) {
  const v = vigenciaTexto(d)
  return v === '—' || v === 'a conferir' ? ROTULO_DOC[tipo] : `${ROTULO_DOC[tipo]} ${v}`
}

/** Link para abrir o documento oficial na página do trecho (só http/https; o leitor de PDF entende #page=). */
export function linkPagina(url, pagina) {
  if (typeof url !== 'string' || !/^https?:\/\//i.test(url)) return null
  return pagina ? `${url.split('#')[0]}#page=${pagina}` : url
}

/** Documentos de plano com leitura por regras utilizável (tem trecho; PDF sem texto ou com erro fica de fora). */
export function planosLidos(o) {
  return PLANOS.filter((t) => o.docs?.[t]?.leitura && !o.docs[t].leitura.erro && !o.docs[t].leitura.sem_texto)
    .map((t) => ({ tipo: t, doc: o.docs[t], leitura: o.docs[t].leitura }))
}

/** Situação da leitura de um órgão, para o estado vazio: sem_plano | pendente | sem_texto | erro | ok. */
export function estadoLeitura(o) {
  const comDoc = PLANOS.filter((t) => ['encontrado', 'vencido'].includes(o.docs?.[t]?.situacao))
  if (!comDoc.length) return 'sem_plano'
  if (planosLidos(o).length) return 'ok'
  const ls = comDoc.map((t) => o.docs[t].leitura).filter(Boolean)
  if (!ls.length) return 'pendente'
  if (ls.some((l) => l.sem_texto)) return 'sem_texto'
  return 'erro'
}

/** Análise geral do órgão: por categoria, os pontos de todos os planos lidos. Cada ponto traz trecho e página;
 *  ponto sem trecho não entra (regra do João: sem trecho, não aparece). */
export function pontosGerais(o) {
  const out = {}
  for (const { tipo, doc, leitura } of planosLidos(o)) {
    for (const [cat, pontos] of Object.entries(leitura.geral || {})) {
      for (const p of pontos || []) {
        if (!p?.trecho || !p.pagina) continue
        ;(out[cat] ||= []).push({ ...p, tipo, doc: rotuloDoc(tipo, doc), link: linkPagina(doc.url, p.pagina) })
      }
    }
  }
  return out
}

/** Aderência ao portfólio TLS somada entre os planos: uma linha por oferta (ou família), a força mais alta vence.
 *  Devolve null quando nenhum plano foi lido com a base de ofertas (diferente de "sem aderência", que é []). */
export function aderenciaDoOrgao(o) {
  const lidos = planosLidos(o).filter((x) => Array.isArray(x.leitura.aderencia))
  if (!lidos.length) return null
  const m = new Map()
  for (const { tipo, doc, leitura } of lidos) {
    for (const a of leitura.aderencia) {
      const k = `${a.tipo}:${a.id}`
      const cur = m.get(k) || { tipo: a.tipo, id: a.id, nome: a.nome, familia: a.familia, forca: a.forca, trechos: [] }
      if ((ORDEM_FORCA[a.forca] ?? 9) < (ORDEM_FORCA[cur.forca] ?? 9)) cur.forca = a.forca
      for (const t of a.trechos || []) {
        if (t?.trecho && t.pagina) cur.trechos.push({ ...t, tipo, doc: rotuloDoc(tipo, doc), link: linkPagina(doc.url, t.pagina) })
      }
      if (cur.trechos.length) m.set(k, cur)
    }
  }
  return [...m.values()].map((a) => ({ ...a, trechos: a.trechos.sort((x, y) => (ORDEM_FORCA[x.forca] ?? 9) - (ORDEM_FORCA[y.forca] ?? 9)) }))
    .sort((a, b) => (ORDEM_FORCA[a.forca] ?? 9) - (ORDEM_FORCA[b.forca] ?? 9) || b.trechos.length - a.trechos.length || a.nome.localeCompare(b.nome))
}

/** Data mais recente em que a coleta de planos passou por algum órgão (YYYY-MM-DD) ou null. */
export function ultimaColeta(orgaos) {
  let max = null
  for (const o of orgaos) for (const t of TIPOS_DOC) {
    const d = (o.docs?.[t]?.coletado_em || '').slice(0, 10)
    if (d && (!max || d > max)) max = d
  }
  return max
}

/** Segunda linha da célula do documento na lista: vigência, origem ou motivo. */
export function detalheDoc(tipo, d, ano) {
  if (!d) return '—'
  if (d.situacao === 'encontrado' || d.situacao === 'vencido') {
    if (tipo === 'PCA' && d.origem === 'pncp') return `${d.vigencia?.[1] || ano} · itens de TI no PNCP`
    return vigenciaTexto(d)
  }
  if (d.situacao === 'bloqueado') return d.observacao || 'o site recusa coleta automática'
  return '—'
}
