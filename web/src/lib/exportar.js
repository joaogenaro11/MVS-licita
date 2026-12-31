// Exportação para Excel do que está filtrado na tela (Oportunidades e Atas).
import { linkDe } from './link.js'
import { baixarXlsx } from './xlsx.js'

const TIPOS = { contratacao: 'Contratação', pca: 'PCA', contrato: 'Contrato', ata: 'Ata' }
const ESF = { F: 'Federal', E: 'Estadual', M: 'Municipal', D: 'Distrital', N: 'Não informada' }
const FAIXAS = { alta: 'Alta prioridade', analisar: 'Analisar', indireto: 'Potencial indireto', baixa: 'Baixa aderência' }
const VIG = { vigente: 'Vigente', vence_em_breve: 'Vence em breve', encerrada: 'Encerrada', cancelada: 'Cancelada', inconsistente: 'Vigência a conferir', sem_data: 'Vigência não informada' }
const ADES = { potencial_verificar: 'Potencial de adesão a verificar', restricao_identificada: 'Restrição de adesão identificada', nao_determinada: 'Adesão não determinada', encerrada: 'Ata encerrada/vencida' }
const NIVEL = { atende: 'Atende', proximo: 'Próximo' }

const cl = (r) => r.classificacao || {}
export const vendedor = (r) => {
  const c = cl(r)
  if (!('territorio' in c)) return null
  const t = c.territorio
  if (!t?.bsb) return '(SEM DONO)'
  return t.via === 'uf' ? `${t.bsb} (pela UF${t.uf ? ` ${t.uf}` : ''})` : t.bsb
}
const familias = (r, fam) => (cl(r).familias || []).map((id) => fam?.[id]?.nome || id).join('; ')
const atestados = (r) => (cl(r).atestados?.lista || []).map((a) => `${NIVEL[a.nivel] || a.nivel}: ${a.titulo}`).join(' | ')

export function colunasOportunidades({ estagios = {}, familias: fam = {}, loc } = {}) {
  return [
    { titulo: 'Aderência (0-100)', valor: (r) => cl(r).score ?? null, tipo: 'numero', largura: 10 },
    { titulo: 'Faixa', valor: (r) => FAIXAS[cl(r).faixa] || cl(r).faixa, largura: 16 },
    { titulo: 'Tipo', valor: (r) => TIPOS[r.tipo] || r.tipo, largura: 12 },
    { titulo: 'Estágio', valor: (r) => estagios[r.estagio] || r.estagio, largura: 18 },
    { titulo: 'Modalidade', valor: (r) => r.modalidade?.nome, largura: 18 },
    { titulo: 'Órgão', valor: (r) => r.orgao?.nome, largura: 40 },
    { titulo: 'Esfera', valor: (r) => ESF[r.orgao?.esfera] || r.orgao?.esfera, largura: 10 },
    { titulo: 'Unidade compradora', valor: (r) => r.unidade?.nome, largura: 30 },
    { titulo: 'Município', valor: (r) => r.unidade?.municipio, largura: 18 },
    { titulo: 'UF', valor: (r) => r.unidade?.uf, largura: 6 },
    { titulo: 'Objeto', valor: (r) => r.objeto, largura: 80 },
    { titulo: 'Valor estimado (R$)', valor: (r) => (Number(r.valor_estimado) > 0 ? Number(r.valor_estimado) : null), tipo: 'moeda', largura: 18 },
    { titulo: 'Valor homologado (R$)', valor: (r) => (Number(r.valor_homologado) > 0 ? Number(r.valor_homologado) : null), tipo: 'moeda', largura: 18 },
    { titulo: 'Publicação', valor: (r) => r.data_publicacao, tipo: 'data', largura: 12 },
    { titulo: 'Propostas até', valor: (r) => r.data_encerramento_proposta, tipo: 'data', largura: 12 },
    { titulo: 'Famílias TLS', valor: (r) => familias(r, fam), largura: 30 },
    { titulo: 'Ofertas TLS', valor: (r) => (cl(r).ofertas || []).join('; '), largura: 30 },
    { titulo: 'Atestado (nível)', valor: (r) => NIVEL[cl(r).atestados?.nivel] || null, largura: 12 },
    { titulo: 'Atestados que casaram', valor: atestados, largura: 50 },
    { titulo: 'Vendedor (território)', valor: vendedor, largura: 24 },
    { titulo: 'Vendedor de renovação', valor: (r) => cl(r).territorio?.renovacao, largura: 20 },
    { titulo: 'Nº PNCP', valor: (r) => r.id, largura: 30 },
    { titulo: 'Link PNCP', valor: (r) => r.links?.pncp, largura: 40 },
    { titulo: 'Portal de compras', valor: (r) => r.links?.origem, largura: 40 },
    { titulo: 'Link no Radar', valor: (r) => linkDe(r, loc), largura: 40 },
  ]
}

export function colunasAtas({ familias: fam = {}, loc } = {}) {
  return [
    { titulo: 'Aderência (0-100)', valor: (r) => cl(r).score ?? null, tipo: 'numero', largura: 10 },
    { titulo: 'Vigência', valor: (r) => VIG[r.vigencia_status] || r.vigencia_status, largura: 16 },
    { titulo: 'Vigência até', valor: (r) => r.vigencia_fim, tipo: 'data', largura: 12 },
    { titulo: 'Adesão', valor: (r) => ADES[r.adesao_status] || r.adesao_status, largura: 28 },
    { titulo: 'Órgão gerenciador', valor: (r) => r.orgao?.nome, largura: 40 },
    { titulo: 'UF', valor: (r) => r.unidade?.uf, largura: 6 },
    { titulo: 'Objeto', valor: (r) => r.objeto, largura: 80 },
    { titulo: 'Valor da contratação (R$)', valor: (r) => (Number(r.compra?.valor) > 0 ? Number(r.compra.valor) : null), tipo: 'moeda', largura: 18 },
    { titulo: 'Fornecedores', valor: (r) => (r.fornecedores || []).map((f) => f.nome).filter(Boolean).join('; '), largura: 40 },
    { titulo: 'Famílias TLS', valor: (r) => familias(r, fam), largura: 30 },
    { titulo: 'Ofertas TLS', valor: (r) => (cl(r).ofertas || []).join('; '), largura: 30 },
    { titulo: 'Atestado (nível)', valor: (r) => NIVEL[cl(r).atestados?.nivel] || null, largura: 12 },
    { titulo: 'Vendedor (território)', valor: vendedor, largura: 24 },
    { titulo: 'Nº PNCP', valor: (r) => r.id, largura: 30 },
    { titulo: 'Link PNCP', valor: (r) => r.links?.pncp, largura: 40 },
    { titulo: 'Link no Radar', valor: (r) => linkDe(r, loc), largura: 40 },
  ]
}

const hoje = () => new Date().toISOString().slice(0, 10)
export const exportarOportunidades = (lista, opts) =>
  baixarXlsx(`radar-tls-oportunidades-${hoje()}.xlsx`, lista, colunasOportunidades(opts), 'Oportunidades')
export const exportarAtas = (lista, opts) =>
  baixarXlsx(`radar-tls-atas-${hoje()}.xlsx`, lista, colunasAtas(opts), 'Atas')

// Análise de Compras: uma linha por órgão, com a situação de cada documento (o que está filtrado na tela).
const SIT = { encontrado: 'Encontrado', vencido: 'Vencido', nao_localizado: 'Não localizado', bloqueado: 'Coleta bloqueada', nao_verificado: 'Não verificado' }
const vig = (d) => {
  if (!d || !['encontrado', 'vencido'].includes(d.situacao)) return null
  const [ini, fim] = d.vigencia || []
  return fim ? (ini && ini !== fim ? `${ini}-${fim}` : String(fim)) : 'a conferir'
}
export function colunasAnalise() {
  const doc = (t, rot) => [
    { titulo: `${rot}: situação`, valor: (o) => SIT[o.docs?.[t]?.situacao || 'nao_verificado'], largura: 16 },
    { titulo: `${rot}: vigência`, valor: (o) => vig(o.docs?.[t]), largura: 12 },
    { titulo: `${rot}: link oficial`, valor: (o) => o.docs?.[t]?.url || null, largura: 40 },
  ]
  return [
    { titulo: 'Órgão', valor: (o) => o.nome, largura: 44 },
    { titulo: 'CNPJ', valor: (o) => o.cnpj, largura: 16 },
    { titulo: 'UF', valor: (o) => o.uf, largura: 6 },
    { titulo: 'Vendedor', valor: (o) => (o.vendedor ? `${o.vendedor}${o.via === 'uf' ? ' (pela UF)' : ''}` : '(SEM DONO)'), largura: 24 },
    { titulo: 'Na carteira', valor: (o) => (o.na_carteira ? 'Sim' : 'Não'), largura: 10 },
    ...doc('PCA', 'PCA'), ...doc('PDTI', 'PDTI'), ...doc('PDTIC', 'PDTIC/PTIC'), ...doc('PETI', 'PETI'),
    { titulo: 'Compras de SOC (base histórica)', valor: (o) => o.soc?.compras || 0, tipo: 'numero', largura: 12 },
    { titulo: 'Última compra de SOC', valor: (o) => o.soc?.ultima || null, tipo: 'data', largura: 12 },
    { titulo: 'Itens de SOC no PCA do ano-alvo', valor: (o) => o.soc?.pca_ano_alvo || 0, tipo: 'numero', largura: 12 },
    { titulo: 'Itens de PCA no Radar', valor: (o) => o.no_radar?.pca_itens || 0, tipo: 'numero', largura: 10 },
    { titulo: 'Oportunidades abertas no Radar', valor: (o) => o.no_radar?.oportunidades_abertas || 0, tipo: 'numero', largura: 10 },
    { titulo: 'Atas vigentes no Radar', valor: (o) => o.no_radar?.atas_vigentes || 0, tipo: 'numero', largura: 10 },
  ]
}
export const exportarAnalise = (lista) =>
  baixarXlsx(`radar-tls-analise-de-compras-${hoje()}.xlsx`, lista, colunasAnalise(), 'Análise de Compras')
