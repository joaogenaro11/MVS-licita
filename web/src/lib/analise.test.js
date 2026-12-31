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

// ------------------------------------------------------------------ tela
import { aderenciaDoOrgao, detalheDoc, estadoLeitura, linkPagina, pontosGerais, ultimaColeta } from './analise.js'

const lido = {
  cnpj: '00000000000191', nome: 'Órgão Exemplo', docs: {
    PCA: { situacao: 'encontrado', origem: 'pncp', vigencia: [2027, 2027], itens_ti_coletados: 3, coletado_em: '2026-12-20T10:00:00' },
    PDTIC: { situacao: 'encontrado', url: 'https://exemplo.gov.br/pdtic.pdf', vigencia: [2025, 2027], coletado_em: '2026-12-21',
      leitura: { metodo: 'regras', geral: {
        prioridade: [{ trecho: 'priorizar a segurança', pagina: 14, termos: ['priorizar'] }, { trecho: '', pagina: 3 }],
        orcamento: [{ trecho: 'previsão de R$ 1.000,00', pagina: 40, termos: ['previsão'], valor: 1000 }],
      }, aderencia: [
        { tipo: 'oferta', id: 'o1', nome: 'Oferta B', forca: 'Média', trechos: [{ trecho: 'monitoramento', pagina: 2, forca: 'Média', termos: ['monitoramento'] }] },
        { tipo: 'oferta', id: 'o2', nome: 'Oferta A', forca: 'Forte', trechos: [{ trecho: 'SIEM', pagina: 5, forca: 'Forte', termos: ['siem'] }] },
      ] } },
    PDTI: { situacao: 'vencido', url: 'javascript:alert(1)', vigencia: [2024, 2026], leitura: { sem_texto: true, geral: {}, aderencia: [] } },
  },
}

test('pontosGerais: só pontos com trecho e página, com documento e link para a página', () => {
  const g = pontosGerais(lido)
  assert.equal(g.prioridade.length, 1)
  assert.equal(g.prioridade[0].doc, 'PDTIC / PTIC 2025–2027')
  assert.equal(g.prioridade[0].link, 'https://exemplo.gov.br/pdtic.pdf#page=14')
  assert.equal(g.orcamento[0].trecho, 'previsão de R$ 1.000,00')
  assert.equal(g.iniciativa, undefined)
})

test('aderenciaDoOrgao: Forte antes de Média; null quando nada foi lido com a base de ofertas', () => {
  const a = aderenciaDoOrgao(lido)
  assert.deepEqual(a.map((x) => x.nome), ['Oferta A', 'Oferta B'])
  assert.equal(a[0].trechos[0].link, 'https://exemplo.gov.br/pdtic.pdf#page=5')
  const semBase = { docs: { PDTIC: { situacao: 'encontrado', url: 'https://x.gov.br/a.pdf', leitura: { geral: {}, aderencia: null } } } }
  assert.equal(aderenciaDoOrgao(semBase), null)
  const semCasar = { docs: { PDTIC: { situacao: 'encontrado', url: 'https://x.gov.br/a.pdf', leitura: { geral: {}, aderencia: [] } } } }
  assert.deepEqual(aderenciaDoOrgao(semCasar), [])
})

test('linkPagina recusa esquemas que não são http(s)', () => {
  assert.equal(linkPagina('javascript:alert(1)', 2), null)
  assert.equal(linkPagina('https://a.gov.br/x.pdf#old', 3), 'https://a.gov.br/x.pdf#page=3')
})

test('estadoLeitura distingue sem plano, pendente, PDF sem texto e lido', () => {
  assert.equal(estadoLeitura(lido), 'ok')
  assert.equal(estadoLeitura({ docs: { PDTI: { situacao: 'nao_localizado' } } }), 'sem_plano')
  assert.equal(estadoLeitura({ docs: { PDTI: { situacao: 'encontrado' } } }), 'pendente')
  assert.equal(estadoLeitura({ docs: { PDTI: { situacao: 'encontrado', leitura: { sem_texto: true } } } }), 'sem_texto')
  assert.equal(estadoLeitura({ docs: { PDTI: { situacao: 'encontrado', leitura: { erro: 'x' } } } }), 'erro')
})

test('ultimaColeta e detalheDoc', () => {
  assert.equal(ultimaColeta([lido]), '2026-12-21')
  assert.equal(detalheDoc('PCA', lido.docs.PCA, 2027), '2027 · itens de TI no PNCP')
  assert.equal(detalheDoc('PDTIC', lido.docs.PDTIC, 2027), '2025–2027')
  assert.equal(detalheDoc('PETI', { situacao: 'bloqueado', observacao: 'captcha' }, 2027), 'captcha')
  assert.equal(detalheDoc('PETI', { situacao: 'encontrado', vigencia: [2025, null] }, 2027), 'a conferir')
})
