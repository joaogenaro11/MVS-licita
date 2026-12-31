import { test } from 'node:test'
import assert from 'node:assert/strict'
import { filtrarOrgaos, resumoGeral, resumoPorUF, resumoPorVendedor, SEM_DONO, temPlanoVigente, vigenciaTexto } from './analise.js'

const d = (situacao, extra = {}) => ({ situacao, ...extra })
const NV = d('nao_verificado')
const orgaos = [
  { cnpj: '11111111000111', nome: 'Órgão Um', uf: 'DF', vendedor: 'Vend A', via: 'conta', na_carteira: true,
    docs: { PCA: d('encontrado', { vigencia: [2027, 2027] }), PDTI: d('vencido', { vigencia: [2024, 2026], novo_ciclo_esperado: true }),
      PDTIC: d('encontrado', { vigencia: [2025, 2027] }), PETI: d('nao_localizado') },
    soc: { compras: 2, pca_ano_alvo: 0, ultima: '2025-06-10', evidencias: [] } },
  { cnpj: '22222222000122', nome: 'Orgao Dois', uf: 'DF', vendedor: 'Vend B', via: 'uf', na_carteira: false,
    docs: { PCA: NV, PDTI: d('bloqueado'), PDTIC: NV, PETI: d('encontrado', { vigencia: [null, null] }) },
    soc: { compras: 0, pca_ano_alvo: 1, ultima: null, evidencias: [] } },
  { cnpj: '33333333000133', nome: 'Órgão Três', uf: 'GO', vendedor: null, na_carteira: true,
    docs: { PCA: NV, PDTI: NV, PDTIC: NV, PETI: NV } },
  { cnpj: '44444444000144', nome: 'Quatro', uf: null, vendedor: 'Vend A', via: 'conta', na_carteira: true,
    docs: { PCA: NV, PDTI: NV, PDTIC: NV, PETI: NV } },
]

test('resumo geral: plano vigente = PDTI ou PDTIC encontrado; não verificado não conta como achado', () => {
  assert.deepEqual(resumoGeral(orgaos), { orgaos: 4, verificados: 2, plano_vigente: 1, pca: 1, docs_encontrados: 3, docs_vencidos: 1, novo_ciclo: 1, comprou_soc: 1, planeja_soc: 1 })
  assert.equal(temPlanoVigente(orgaos[1]), false)
})

test('por vendedor: (SEM DONO) por último e conta quem veio pela UF', () => {
  const r = resumoPorVendedor(orgaos)
  assert.deepEqual(r.map((x) => [x.vendedor, x.orgaos, x.via_uf]), [['Vend A', 2, 0], ['Vend B', 1, 1], [SEM_DONO, 1, 0]])
})

test('por UF: vendedor com mais órgãos e os outros; UF desconhecida por último', () => {
  const r = resumoPorUF(orgaos)
  assert.deepEqual(r.map((x) => x.uf), ['DF', 'GO', '—'])
  assert.equal(r[0].vendedor, 'Vend A')
  assert.deepEqual(r[0].outros, [{ vendedor: 'Vend B', orgaos: 1 }])
  assert.equal(r[1].vendedor, SEM_DONO)
})

test('filtros da lista: nome sem acento, CNPJ, vendedor, UF, situação por documento', () => {
  assert.deepEqual(filtrarOrgaos(orgaos, { q: 'orgao' }).map((o) => o.cnpj.slice(0, 1)), ['1', '2', '3'])
  assert.deepEqual(filtrarOrgaos(orgaos, { q: '3333.3333' }).map((o) => o.nome), ['Órgão Três'])
  assert.equal(filtrarOrgaos(orgaos, { vendedor: SEM_DONO }).length, 1)
  assert.equal(filtrarOrgaos(orgaos, { uf: '—' })[0].nome, 'Quatro')
  assert.deepEqual(filtrarOrgaos(orgaos, { tipo: 'PDTI', situacao: 'vencido' }).map((o) => o.nome), ['Órgão Um'])
  assert.deepEqual(filtrarOrgaos(orgaos, { situacao: 'bloqueado' }).map((o) => o.nome), ['Orgao Dois'])
  assert.equal(filtrarOrgaos(orgaos, { carteira: true }).length, 3)
  // SOC: já comprou (base histórica) ou tem item de SOC no PCA do ano-alvo; sem o campo, não conta
  assert.deepEqual(filtrarOrgaos(orgaos, { soc: true }).map((o) => o.nome), ['Órgão Um', 'Orgao Dois'])
})

test('vigência: período, ano único, a conferir e traço', () => {
  assert.equal(vigenciaTexto(orgaos[0].docs.PDTIC), '2025–2027')
  assert.equal(vigenciaTexto(orgaos[0].docs.PCA), '2027')
  assert.equal(vigenciaTexto(orgaos[1].docs.PETI), 'a conferir')
  assert.equal(vigenciaTexto(orgaos[0].docs.PETI), '—')
})
