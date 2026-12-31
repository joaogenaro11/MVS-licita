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
