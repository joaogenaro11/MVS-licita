import { norm } from './format.js'
import { highlightRanges } from './highlight.js'
import { matchQuery, parseQuery, searchText } from './search.js'

/** Índice de busca textual (calculado uma vez por registro). */
export function indexRecord(r) {
  const c = r.classificacao || {}
  const parts = [
    r.id, r.numero, r.processo, r.objeto, r.info_complementar,
    r.orgao?.nome, r.unidade?.nome, r.unidade?.municipio, r.orgao_subrogado,
    (c.ofertas || []).join(' '), (c.termos || []).join(' '), (c.soc_termos || []).join(' '),
    (r.itens || []).map((i) => i.descricao).join(' '),
    (r.fornecedores || []).map((f) => f.nome).join(' '),
    r.fornecedor?.nome,
  ]
  r._q = searchText(parts)
  r._org = norm([r.orgao?.nome, r.unidade?.nome].filter(Boolean).join(' '))
  return r
}

/** Portfólio do registro: ['logo'], ['mvs'], ['logo','mvs'] ou ['transversal']. */
export const portfolioOf = (r) => r.classificacao?.portfolio || []

/** Filtro Tudo / Logo / MVS. "Logo IBM + MVS" aparece nos dois; Transversal só em Tudo. */
export function matchesPortfolio(r, p) {
  if (!p || p === 'tudo') return true
  return portfolioOf(r).includes(p)
}

/** Filtro SOC (Security Operations Center). A marca vem da classificação (privada, só no Supabase):
 *  `soc` = o detector da coleta achou termo de SOC; `so_soc` = é SOC e NÃO casa nenhuma oferta TLS.
 *  Registro só-SOC só aparece quando o filtro SOC está ligado: fora dele não entra nas listas, nos
 *  contadores (Tudo/Logo/MVS, Dashboard) nem no CRM automático. */
export const isSoc = (r) => r?.classificacao?.soc === true
export const isSoSoc = (r) => r?.classificacao?.so_soc === true
export const passaSoc = (r, f) => (f?.soc ? isSoc(r) : !isSoSoc(r))
/** Remove os só-SOC (para contadores e totais que não têm o filtro SOC). */
export const semSoSoc = (records) => records.filter((r) => !isSoSoc(r))

/** "Por que é SOC": termos que casaram e o trecho do texto; null quando o registro não é SOC. */
export function socMotivo(r) {
  const c = r?.classificacao
  if (!c?.soc) return null
  return { termos: c.soc_termos || [], trecho: c.soc_trecho || '' }
}

/** A busca pode ser salva quando tem palavra-chave ou o filtro SOC ligado (os filtros vão junto). */
export const buscaSalvavel = (f) => Boolean((f?.q || '').trim()) || Boolean(f?.soc)

/** Qual selo de SOC o card leva: 'soc' (SOC com oferta TLS), 'so_soc' (fora do portfólio TLS) ou null. */
export const socBadgeKind = (r) => (!isSoc(r) ? null : isSoSoc(r) ? 'so_soc' : 'soc')

/** Busca salva com o filtro SOC ligado ganha o selo SOC. */
export const buscaTemSoc = (b) => b?.filtros?.soc === true

/** Contadores dos atalhos (SOC, órgãos prioritários, favoritos): cada um conta o resultado com os OUTROS
 *  filtros atuais e o atalho ligado — com ele ligado, é o total mostrado. `filtrar` = filterItems ou filterAtas. */
export function contagemAtalhos(filtrar, registros, f, ctx) {
  const n = (k) => filtrar(registros, { ...f, [k]: true }, ctx).length
  return { soc: n('soc'), prioritarios: n('prioritarios'), favoritos: n('favoritos') }
}

/** Os termos do SOC são rótulos ("Serviços gerenciados de segurança"); o texto do órgão pode trazer outra
 *  forma ("serviço gerenciado de segurança"). Para destacar, vale o rótulo, o que está entre parênteses e
 *  o rótulo no singular. */
export function socTermosDestaque(termos = []) {
  const out = new Set()
  const sing = (t) => t.split(/\s+/).map((w) => (w.length > 4 && /s$/i.test(w) ? w.slice(0, -1) : w)).join(' ')
  for (const t of termos) {
    out.add(t)
    out.add(sing(t))
    const m = t.match(/^(.*?)\s*\((.+)\)\s*$/)
    if (m) for (const p of [m[1], m[2]]) { out.add(p); out.add(sing(p)) }
  }
  return [...out].filter(Boolean)
}

/** Onde o termo de SOC aparece no texto atual do registro: objeto, itens (quantos) e informação complementar. */
export function socFontes(r, termos = []) {
  const t = socTermosDestaque(termos)
  const acha = (txt) => highlightRanges(txt || '', t).length > 0
  return {
    objeto: acha(r?.objeto),
    itens: (r?.itens || []).filter((i) => acha(i.descricao)).length,
    info: acha(r?.info_complementar) && r?.info_complementar !== r?.objeto,
  }
}

export function portfolioCounts(records) {
  const n = { tudo: records.length, logo: 0, mvs: 0 }
  for (const r of records) {
    const pf = portfolioOf(r)
    if (pf.includes('logo')) n.logo += 1
    if (pf.includes('mvs')) n.mvs += 1
  }
  return n
}

export function portfolioLabel(pf = []) {
  if (pf.includes('logo') && pf.includes('mvs')) return 'Logo IBM + MVS'
  if (pf.includes('logo')) return 'Logo IBM'
  if (pf.includes('mvs')) return 'MVS'
  return pf.length ? 'Transversal' : ''
}

/** Aplica a busca: devolve os registros que casam, cada um com a lista de termos que casaram
 *  em `_casou` (usada para ordenar e para mostrar "casou: ..." no card). */
export function applySearch(records, q) {
  const parsed = parseQuery(q)
  if (parsed.mode === 'vazio') {
    for (const r of records) r._casou = null
    return records
  }
  const out = []
  for (const r of records) {
    const m = matchQuery(parsed, r._q || '')
    if (m && m.length) { r._casou = m.map((t) => t.label); out.push(r) } else r._casou = null
  }
  return out
}

/** Ordenação: primeiro quem casou MAIS termos da busca; depois o critério escolhido. */
export const bySearchThen = (sortFn) => (a, b) => ((b._casou?.length || 0) - (a._casou?.length || 0)) || sortFn(a, b)

export function matchesPriority(r, terms) {
  if (!terms || !terms.length) return false
  const cnpj = (r.orgao?.cnpj || '').replace(/\D/g, '')
  return terms.some((t) => {
    const digits = t.replace(/\D/g, '')
    if (digits.length >= 8 && /^[\d./-]+$/.test(t.trim())) return cnpj.startsWith(digits)
    const nt = norm(t)
    return nt && r._org.includes(nt)
  })
}

export function matchesPartner(r, partners) {
  if (!partners?.length) return []
  const names = [...(r.fornecedores || []).map((f) => f.nome), r.fornecedor?.nome].filter(Boolean).map(norm)
  return partners.filter((p) => {
    const np = norm(p)
    return np && names.some((n) => new RegExp(`(^|[^a-z0-9])${np.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}([^a-z0-9]|$)`).test(n))
  })
}

/** Valor exibido no card: ata → valor da contratação de origem; demais → estimado, ou
 *  homologado quando não houver estimado. null = sem valor informado (ou sigiloso). */
export const REGIOES = {
  norte: { label: 'Norte', ufs: ['AC', 'AP', 'AM', 'PA', 'RO', 'RR', 'TO'] },
  nordeste: { label: 'Nordeste', ufs: ['AL', 'BA', 'CE', 'MA', 'PB', 'PE', 'PI', 'RN', 'SE'] },
  centro_oeste: { label: 'Centro-Oeste', ufs: ['DF', 'GO', 'MT', 'MS'] },
  sudeste: { label: 'Sudeste', ufs: ['ES', 'MG', 'RJ', 'SP'] },
  sul: { label: 'Sul', ufs: ['PR', 'RS', 'SC'] },
}
export const FOCO_OPTS = [{ value: 'df_federal', label: 'DF + órgãos federais' },
  ...Object.entries(REGIOES).map(([value, r]) => ({ value, label: r.label }))]

/** Foco geográfico: vazio = nacional; DF + federais; ou uma das 5 regiões (pela UF da unidade). */
export function passaFoco(r, foco) {
  if (!foco) return true
  if (foco === 'df_federal') return r.orgao?.esfera === 'F' || r.unidade?.uf === 'DF'
  const reg = REGIOES[foco]
  return reg ? reg.ufs.includes(r.unidade?.uf) : true
}

export function valorCard(r) {
  const n = (x) => (Number(x) > 0 ? Number(x) : null)
  if (r.tipo === 'ata') return n(r.compra?.valor)
  return n(r.valor_estimado) ?? n(r.valor_homologado)
}

/** Filtro de valor (mínimo/máximo) sobre o valor do card. Registro sem valor continua
 *  aparecendo, a menos que "Ocultar sem valor" esteja marcado. */
export function passaValor(r, f) {
  const v = valorCard(r)
  if (v == null) return !f.ocultarSemValor
  return inRange(v, f.vmin, f.vmax)
}

const inRange = (v, min, max) => {
  if (min !== '' && min != null && !(v >= Number(min))) return false
  if (max !== '' && max != null && !(v <= Number(max))) return false
  return true
}

/** Atestados de capacidade técnica (base privada, avaliada na coleta). */
export const ATESTADO_OPTS = [
  { value: 'atende', label: 'Atende (o atestado cobre o pedido)' },
  { value: 'proximo', label: 'Próximo (cobre parte)' },
  { value: 'algum', label: 'Atende ou próximo' },
  { value: 'nenhum', label: 'Sem atestado' },
]
export function passaAtestado(r, v) {
  if (!v) return true
  const n = r.classificacao?.atestados?.nivel || null
  if (v === 'algum') return n === 'atende' || n === 'proximo'
  if (v === 'nenhum') return !n
  return n === v
}

/** Território: vendedor BSB ou de renovação da conta do órgão na carteira.
 *  SEM DONO = a coleta avaliou o território e o órgão não tem vendedor BSB (fora da carteira
 *  ou conta sem vendedor). Sem a base de territórios, o campo nem existe e nada é marcado. */
export const SEM_TERRITORIO = '__sem'
export const semDono = (c) => Boolean(c) && 'territorio' in c && !c.territorio?.bsb
export function passaTerritorio(r, v) {
  if (!v) return true
  const t = r.classificacao?.territorio
  if (v === SEM_TERRITORIO) return semDono(r.classificacao)
  return Boolean(t) && (t.bsb === v || t.renovacao === v)
}
export function territorioOpts(meta, nomeUsuario) {
  const nomes = meta?.lookups?.territorios || []
  const meu = nomes.find((n) => norm(n) === norm(nomeUsuario))
  return [
    ...(meu ? [{ value: meu, label: `Meu território (${meu})` }] : []),
    ...nomes.filter((n) => n !== meu).map((n) => ({ value: n, label: n })),
    { value: SEM_TERRITORIO, label: '(SEM DONO)' },
  ]
}

/** Filtro de oportunidades (contratações, PCA, contratos). Todos os critérios são opcionais. */
export function filterItems(items, f, ctx = {}) {
  const org = norm(f.orgao)
  const mun = norm(f.municipio)
  return applySearch(items, f.q).filter((r) => {
    const c = r.classificacao || {}
    if (!passaSoc(r, f)) return false
    if (!matchesPortfolio(r, f.portfolio)) return false
    if (org && !r._org.includes(org)) return false
    if (f.uf && r.unidade?.uf !== f.uf) return false
    if (mun && !norm(r.unidade?.municipio).includes(mun)) return false
    if (f.tipo && r.tipo !== f.tipo) return false
    if (f.modalidade && r.modalidade?.nome !== f.modalidade) return false
    if (f.estagio && r.estagio !== f.estagio) return false
    if (f.oferta && !(c.ofertas || []).includes(f.oferta)) return false
    if (f.selo && !(c.selos || []).some((x) => x.tipo === f.selo)) return false
    if (!passaValor(r, f)) return false
    if (f.scoreMin && !((c.score ?? -1) >= Number(f.scoreMin))) return false
    if (f.familia && !(c.familias || []).includes(f.familia)) return false
    if (f.pubDe && !((r.data_publicacao || '') >= f.pubDe)) return false
    if (f.pubAte && !((r.data_publicacao || '').slice(0, 10) <= f.pubAte)) return false
    if (f.prazoAte) {
      const p = (r.data_encerramento_proposta || '').slice(0, 10)
      if (!p || p > f.prazoAte) return false
    }
    if (!passaFoco(r, f.foco)) return false
    if (!passaAtestado(r, f.atestado)) return false
    if (!passaTerritorio(r, f.territorio)) return false
    if (f.prioritarios && !matchesPriority(r, ctx.priorityOrgs)) return false
    if (f.favoritos && !ctx.isFav?.(r.id)) return false
    return true
  })
}

export function filterAtas(atas, f, ctx = {}) {
  const org = norm(f.orgao)
  return applySearch(atas, f.q).filter((a) => {
    const c = a.classificacao || {}
    if (!passaSoc(a, f)) return false
    if (!matchesPortfolio(a, f.portfolio)) return false
    if (org && !a._org.includes(org)) return false
    if (f.vigencia === 'vigentes' && !['vigente', 'vence_em_breve'].includes(a.vigencia_status)) return false
    if (f.vigencia === 'vence_em_breve' && a.vigencia_status !== 'vence_em_breve') return false
    if (f.vigencia === 'encerradas' && !['encerrada', 'cancelada'].includes(a.vigencia_status)) return false
    if (f.vigencia === 'a_conferir' && !['inconsistente', 'sem_data'].includes(a.vigencia_status)) return false
    if (f.adesao && a.adesao_status !== f.adesao) return false
    if (f.oferta && !(c.ofertas || []).includes(f.oferta)) return false
    if (f.selo && !(c.selos || []).some((x) => x.tipo === f.selo)) return false
    if (!passaValor(a, f)) return false
    if (f.scoreMin && !((c.score ?? -1) >= Number(f.scoreMin))) return false
    if (f.familia && !(c.familias || []).includes(f.familia)) return false
    if (f.uf && a.unidade?.uf !== f.uf) return false
    if (!passaFoco(a, f.foco)) return false
    if (!passaAtestado(a, f.atestado)) return false
    if (!passaTerritorio(a, f.territorio)) return false
    if (f.prioritarios && !matchesPriority(a, ctx.priorityOrgs)) return false
    if (f.favoritos && !ctx.isFav?.(a.id)) return false
    return true
  })
}

export const SORTS = {
  // nota de aderência (maior primeiro); empate: publicação mais recente
  score: (a, b) => ((b.classificacao?.score ?? -1) - (a.classificacao?.score ?? -1))
    || (b.data_publicacao || '').localeCompare(a.data_publicacao || ''),
  valor: (a, b) => (b.valor_estimado ?? b.compra?.valor ?? 0) - (a.valor_estimado ?? a.compra?.valor ?? 0),
  publicacao: (a, b) => (b.data_publicacao || '').localeCompare(a.data_publicacao || ''),
  prazo: (a, b) => (a.data_encerramento_proposta || '9999').localeCompare(b.data_encerramento_proposta || '9999'),
  vencimento: (a, b) => (a.vigencia_fim || '9999').localeCompare(b.vigencia_fim || '9999'),
}

const tokens = (t) => new Set((norm(t).match(/[a-z0-9]{3,}/g) || []))
const jaccard = (a, b) => {
  let i = 0
  for (const x of a) if (b.has(x)) i++
  return i / Math.max(1, a.size + b.size - i)
}

/** Soma valores estimados (contratações e itens de PCA) SEM duplicidade e ignorando valores
 *  ausentes/sigilosos. Conta uma vez só: o mesmo registro (id), o mesmo item de PCA repetido
 *  (mesmo órgão, descrição e valor — ex.: planos 2026 e 2027) e o edital republicado (mesmo órgão
 *  e valor, objeto ≥ 60% igual). Atas e contratos não entram (são a mesma demanda já contada). */
export function aggregateValue(items) {
  const seen = new Set()
  const grupos = new Map()
  let total = 0
  let n = 0
  let dup = 0
  for (const r of items) {
    if (seen.has(r.id)) continue
    seen.add(r.id)
    if (!['contratacao', 'pca'].includes(r.tipo)) continue
    const v = Number(r.valor_estimado)
    if (!v || v <= 0) continue
    const key = `${r.tipo}|${r.orgao?.cnpj || r.orgao?.nome || ''}|${v.toFixed(2)}`
    const tk = tokens(r.objeto)
    const lista = grupos.get(key) || []
    const limiar = r.tipo === 'pca' ? 0.999 : 0.6
    if (lista.some((o) => jaccard(tk, o) >= limiar)) { dup += v; continue }
    lista.push(tk)
    grupos.set(key, lista)
    total += v
    n += 1
  }
  return { total, n, duplicado: dup }
}

export function uniqueSorted(values) {
  return [...new Set(values.filter(Boolean))].sort((a, b) => a.localeCompare(b, 'pt-BR'))
}

/** Atalhos (chips) da barra: já têm botão próprio, então não entram na conta de "Mais filtros (N)". */
export const FILTROS_ATALHO = ['soc', 'prioritarios', 'favoritos']

/** Quantos filtros estão fora do valor inicial (`vazio`). `ignorar` lista chaves que não contam
 *  (atalhos, portfólio). Uma ata começa com vigência "vigentes": só conta se mudar disso. */
export function filtrosAtivos(filters, vazio, ignorar = []) {
  return Object.entries(filters || {}).filter(([k, v]) => {
    if (ignorar.includes(k)) return false
    const base = k in vazio ? vazio[k] : (typeof v === 'boolean' ? false : '')
    return v != null && v !== base
  }).length
}
