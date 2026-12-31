// Teste funcional da interface (Playwright), independente dos dados: roda tanto com dados
// sintéticos locais quanto com o site construído a partir de dados REAIS no CI.
//
//   node tests-e2e/ui-check.mjs http://localhost:4173/ [pasta-de-screenshots]
//
// Sai com código 1 se qualquer verificação falhar. Imprime um checklist PASS/FAIL.
import { chromium } from 'playwright'

const BASE = process.argv[2] || 'http://localhost:4173/'
const SHOTS = process.argv[3] || ''
const results = []
const check = (name, ok, detail = '') => {
  results.push({ name, ok: Boolean(ok), detail })
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? ` — ${detail}` : ''}`)
}
const safe = async (name, fn) => {
  try { await fn() } catch (e) { check(name, false, e.message.split('\n')[0]) }
}

const browser = await chromium.launch()
const errors = []
const newPage = async (opts = {}, collectErrors = true) => {
  const ctx = await browser.newContext({ viewport: { width: 1366, height: 900 }, ...opts })
  const p = await ctx.newPage()
  if (collectErrors) {
    p.on('pageerror', (e) => errors.push(e.message))
    p.on('console', (m) => { if (m.type() === 'error' && !/favicon|fonts\.g/.test(m.text())) errors.push(m.text()) })
  }
  return p
}
const shot = async (p, name) => { if (SHOTS) await p.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true }) }
const nav = async (p, label) => { await p.locator('nav[aria-label="Navegação principal"] button', { hasText: label }).click() }
const countText = async (p) => {
  const t = await p.locator('text=/resultado\\(s\\) na base coletada/').first().innerText()
  return Number(t.replace(/\D/g, '').slice(0, 7) || 0)
}

const page = await newPage()
await page.goto(BASE, { waitUntil: 'networkidle' })

// 1. Dashboard
await safe('Dashboard carrega com KPIs e data da última coleta', async () => {
  await page.waitForSelector('text=Radar de Demanda Pública', { timeout: 15000 })
  const kpis = ['Oportunidades encontradas', 'Propostas abertas', 'Demandas em planejamento (PCA)', 'Alta aderência (80+)',
    'Atas vigentes relevantes', 'Atas com potencial de adesão a avaliar', 'Valor estimado agregado']
  const missing = []
  for (const k of kpis) if (!(await page.locator(`text=${k}`).count())) missing.push(k)
  const ultima = await page.locator('text=Última coleta:').count()
  check('Dashboard carrega com KPIs e data da última coleta', missing.length === 0 && ultima > 0,
    missing.length ? `faltando: ${missing.join(', ')}` : '')
})
await safe('Painel "Oportunidades por família": famílias na ordem, quantidade, valor e clique filtra', async () => {
  const painel = page.locator('section[aria-label="Oportunidades por família"]')
  const itens = painel.locator('li button')
  const n = await itens.count()
  const primeiro = itens.first()
  const titulo = (await primeiro.getAttribute('title')) || ''
  const habilitado = painel.locator('li button:not([disabled])').first()
  const nome = (await habilitado.locator('span').first().innerText()).trim()
  const qtd = Number(((await habilitado.locator('span').nth(1).innerText()).split('·')[0]).replace(/\D/g, ''))
  await habilitado.click()
  await page.waitForSelector('text=/resultado\\(s\\) na base coletada/')
  const filtrado = await countText(page)
  await page.click('text=limpar filtros')
  check('Painel "Oportunidades por família": famílias na ordem, quantidade, valor e clique filtra',
    n >= 3 && filtrado === qtd && titulo.length > 0, `${n} famílias; "${nome}" → ${filtrado} (painel ${qtd})`)
  await page.locator('nav[aria-label="Navegação principal"] button', { hasText: 'Dashboard' }).click()
  await page.waitForSelector('text=Radar de Demanda Pública')
})
await safe('Card "Atualização dos dados" só com título, última coleta e status geral', async () => {
  const card = page.locator('section[aria-label="Atualização dos dados"]')
  const t = await card.innerText()
  const linhas = t.split('\n').map((x) => x.trim()).filter(Boolean)
  const proibidos = ['Contratações (atualizações diárias)', 'Carga histórica', 'Varredura de atas', 'Itens e documentos oficiais', 'PCA']
  const sobra = proibidos.filter((x) => t.includes(x))
  check('Card "Atualização dos dados" só com título, última coleta e status geral',
    linhas.length === 3 && /^Atualização dos dados$/.test(linhas[0]) && /^Última coleta: /.test(linhas[1]) && /^Status geral: /.test(linhas[2]) && !sobra.length,
    linhas.join(' | '))
})
await safe('Análise de Compras: visões, lista de órgãos e página do órgão com as cinco abas', async () => {
  await nav(page, 'Análise de Compras')
  await page.waitForSelector('text=/Já compraram SOC|Análise de Compras ainda está vazia|Não foi possível carregar a Análise/', { timeout: 15000 })
  const vazio = await page.locator('text=/ainda está vazia|Não foi possível carregar a Análise/').count()
  let ok = !vazio
  let detalhe = vazio ? 'sem base da Análise neste build' : ''
  if (!vazio) {
    const visoes = await page.getByRole('tab').allInnerTexts()
    ok = ['Por vendedor', 'Por território (UF)', 'Por conta (órgão)'].every((v) => visoes.includes(v))
    await page.getByRole('tab', { name: 'Por conta (órgão)' }).click()
    const n = Number((await page.getByRole('status', { name: 'Órgãos na lista' }).innerText()).replace(/\D/g, '') || 0)
    ok = ok && n > 0
    await page.locator('main table tbody tr td button').first().click()
    const abas = await page.getByRole('tablist', { name: 'Seções do órgão' }).getByRole('tab').allInnerTexts()
    ok = ok && ['Documentos', 'Análise geral', 'Aderência TLS', 'Compras de SOC', 'No Radar'].every((t) => abas.includes(t))
    for (const t of ['Análise geral', 'Aderência TLS', 'Compras de SOC', 'No Radar']) await page.getByRole('tab', { name: t }).click()
    await page.getByText('← Voltar à lista').click()
    ok = ok && (await page.getByRole('status', { name: 'Órgãos na lista' }).count()) > 0
    detalhe = `${n} órgão(s); abas: ${abas.join(', ')}`
  }
  await shot(page, 'analise-de-compras')
  await nav(page, 'Dashboard')
  await page.waitForSelector('text=Radar de Demanda Pública')
  check('Análise de Compras: visões, lista de órgãos e página do órgão com as cinco abas', ok, detalhe)
})
await safe('Dashboard: destaques só com nota 60+ e KPI "Alta aderência (80+)" abre a lista filtrada', async () => {
  const notas = (await page.locator('main ul > li .num.text-2xl').allInnerTexts()).map(Number)
  const kpiTxt = (await page.locator('button:has-text("Alta aderência (80+)")').first().innerText()).replace('Alta aderência (80+)', '')
  const kpi = Number((kpiTxt.match(/[\d.]+/) || ['0'])[0].replace(/\./g, ''))
  await page.locator('button:has-text("Alta aderência (80+)")').first().click()
  await page.waitForSelector('text=/resultado\\(s\\) na base coletada/')
  const n = await countText(page)
  const cards = (await page.locator('main ul > li .num.text-2xl').allInnerTexts()).map(Number)
  check('Dashboard: destaques só com nota 60+ e KPI "Alta aderência (80+)" abre a lista filtrada',
    notas.every((x) => x >= 60) && n === kpi && cards.every((x) => x >= 80), `destaques ${notas.join(',')} · KPI ${kpi} = lista ${n}`)
  await page.click('text=limpar filtros')
  await page.locator('nav[aria-label="Navegação principal"] button', { hasText: 'Dashboard' }).click()
  await page.waitForSelector('text=Radar de Demanda Pública')
})
await shot(page, '01-dashboard')

// 2. Oportunidades: busca e filtros
let total = 0
await nav(page, 'Oportunidades')
await safe('Listagem de oportunidades com dados coletados', async () => {
  await page.waitForSelector('text=/resultado\\(s\\) na base coletada/')
  total = await countText(page)
  check('Listagem de oportunidades com dados coletados', total > 0, `${total} oportunidades`)
})
await safe('Card limpo: aderência, família, portfólio e alertas (sem nome de oferta)', async () => {
  const card = page.locator('main ul > li').first()
  const txt = await card.innerText()
  const ofertaChips = await page.locator('main ul > li span.rounded-full').count()
  const termosLinha = /Termos:/.test(txt)
  const faixa = /(Alta prioridade|Analisar|Potencial indireto|Baixa aderência)/.test(txt)
  const portfolio = /(Logo IBM \+ MVS|Logo IBM|MVS|Transversal)/.test(txt)
  const familia = await card.locator('[title="Família principal"]').count()
  check('Card limpo: aderência, família, portfólio e alertas (sem nome de oferta)',
    /Valor estimado:/.test(txt) && faixa && portfolio && familia === 1 && ofertaChips === 0 && !termosLinha,
    `faixa ${faixa}, família ${familia}, portfólio ${portfolio}, chips de oferta ${ofertaChips}`)
})
await safe('Sem o selo "oferta indisponível no Brasil" (card e filtro de selos)', async () => {
  const cards = await page.locator('main').innerText()
  await page.click('text=Mais filtros')
  const opcoes = await page.locator('label:has-text("Selo") select option').allInnerTexts()
  await page.click('text=Menos filtros')
  check('Sem o selo "oferta indisponível no Brasil" (card e filtro de selos)',
    !/indispon[ií]vel no Brasil/i.test(cards) && !opcoes.some((o) => /indispon/i.test(o)) && opcoes.some((o) => /falso positivo/i.test(o)),
    opcoes.join(' | '))
})
await safe('Ordenação padrão por aderência (maior primeiro)', async () => {
  const v = (await page.locator('main ul > li .num.text-2xl').allInnerTexts()).map(Number)
  check('Ordenação padrão por aderência (maior primeiro)', v.length > 0 && v.every((x, i) => i === 0 || v[i - 1] >= x), v.slice(0, 8).join(' ≥ '))
})
await safe('Barra de busca: campo largo + Estágio + Família + "Mais filtros" na 1ª linha; dica no campo', async () => {
  const busca = page.locator('input[type="search"]').first()
  const bb = await busca.boundingBox()
  const linha = await page.locator('main > div > div.bg-white').first().boundingBox()
  const est = await page.locator('label:has-text("Estágio") select').first().boundingBox()
  const fam = await page.locator('label:has-text("Família") select').first().boundingBox()
  const mais = await page.locator('button:has-text("Mais filtros")').first().boundingBox()
  const mesmaLinha = [est, fam, mais].every((x) => x && Math.abs((x.y + x.height) - (bb.y + bb.height)) < 6)
  const aderVisivel = await page.locator('label:has-text("Aderência mínima")').count()
  const valorVisivel = await page.locator('select[aria-label="Valor mínimo (atalhos)"]').count()
  const placeholder = (await busca.getAttribute('placeholder')) || ''
  const title = (await busca.getAttribute('title')) || ''
  const dicaSolta = await page.locator('main p', { hasText: 'Separe termos por vírgula' }).count()
  const fopts = await page.locator('label:has-text("Família") select option').count()
  check('Barra de busca: campo largo + Estágio + Família + "Mais filtros" na 1ª linha; dica no campo',
    bb.width >= linha.width * 0.4 && bb.height >= 39 && mesmaLinha && !aderVisivel && !valorVisivel &&
      /vírgula/.test(placeholder) && /aspas/.test(title) && !dicaSolta && fopts >= 3,
    `busca ${Math.round(bb.width)}px de ${Math.round(linha.width)}px · mesma linha ${mesmaLinha} · famílias ${fopts - 1}`)
})
await safe('Filtro de portfólio Tudo / Logo / MVS com contadores', async () => {
  const radios = page.locator('[role="radiogroup"][aria-label="Portfólio"] [role="radio"]')
  const labels = await radios.allInnerTexts()
  const num = (i) => Number((labels[i].match(/\(([\d.]+)\)/) || [0, '0'])[1].replace(/\./g, ''))
  const [tudo, logo, mvs] = [num(0), num(1), num(2)]
  await radios.nth(2).click(); await page.waitForTimeout(200)
  const nMvs = await countText(page)
  const badges = await page.locator('main ul > li').evaluateAll((els) => els.slice(0, 30).map((e) => e.innerText))
  const soMvs = badges.every((t) => /MVS/.test(t))
  await radios.nth(1).click(); await page.waitForTimeout(200)
  const nLogo = await countText(page)
  const badgesL = await page.locator('main ul > li').evaluateAll((els) => els.slice(0, 30).map((e) => e.innerText))
  const soLogo = badgesL.every((t) => /Logo IBM/.test(t))
  await radios.nth(0).click(); await page.waitForTimeout(200)
  check('Filtro de portfólio Tudo / Logo / MVS com contadores',
    tudo === total && nMvs === mvs && nLogo === logo && soMvs && soLogo && (await countText(page)) === total,
    `Tudo ${tudo} · Logo ${logo} · MVS ${mvs}`)
})
await safe('Links oficiais: abrem em nova aba, https/http válidos, sem link genérico', async () => {
  const links = page.locator('main ul > li a[target="_blank"]')
  const n = await links.count()
  let bad = 0
  for (let i = 0; i < Math.min(n, 60); i++) {
    const a = links.nth(i)
    const href = await a.getAttribute('href')
    const rel = await a.getAttribute('rel')
    if (!/^https?:\/\/[^/]+\.[^/]+\/.+/.test(href || '') || !/noopener/.test(rel || '')) bad++
  }
  const portal = await page.locator('main ul > li a', { hasText: /Abrir no (Portal de Compras|PNCP)/ }).count()
  check('Links oficiais: abrem em nova aba, https/http válidos, sem link genérico', n > 0 && bad === 0 && portal > 0,
    `${n} links, ${bad} inválidos, ${portal} botões de acesso direto`)
})
await safe('Busca: dica, vírgula = qualquer termo, aspas = frase exata, "casou:" no card', async () => {
  // termos tirados dos próprios dados exibidos (o teste não depende de quais licitações foram coletadas)
  const dica = /vírgula/.test((await page.locator('input[type="search"]').first().getAttribute('title')) || '') ? 1 : 0
  const objetos = await page.locator('main ul > li button.text-left').allInnerTexts()
  const palavrasDe = (t) => (t.normalize('NFD').replace(/[\u0300-\u036f]/g, '').match(/[A-Za-z]{5,}/g) || [])
  const p1 = palavrasDe(objetos[0] || '')
  const p2 = palavrasDe(objetos[objetos.length - 1] || '')
  const a1 = p1[0] || 'servico'
  const b1 = p2.find((w) => w.toLowerCase() !== a1.toLowerCase()) || 'zzzinexistente'
  const cnt = async (q) => { await page.fill('input[type="search"]', q); await page.waitForTimeout(250); return countText(page) }
  const a = await cnt(a1); const b = await cnt(b1)
  const ou = await cnt(`${a1}, ${b1}`)
  const casou = await page.locator('main ul > li >> text=casou:').count()
  const toks = (objetos[0] || '').split(/\s+/)
  const ok = (w) => /^[\p{L}]{3,}$/u.test(w || '')
  const i = toks.findIndex((w, k) => ok(w) && ok(toks[k + 1]))
  const par = i >= 0 ? [toks[i], toks[i + 1]] : []   // duas palavras VIZINHAS no texto
  const frase = par.length === 2 ? await cnt(`"${par.join(' ')}"`) : 1
  const soltas = par.length === 2 ? await cnt(`${par[1]} ${par[0]}`) : 1
  await page.fill('input[type="search"]', '')
  check('Busca: dica, vírgula = qualquer termo, aspas = frase exata, "casou:" no card',
    dica > 0 && a > 0 && ou >= Math.max(a, b) && ou <= a + b && casou > 0 && frase >= 1 && frase <= soltas,
    `${a1} ${a} · ${b1} ${b} · "${a1}, ${b1}" ${ou} · frase "${par.join(' ')}" ${frase} ≤ palavras ${soltas}`)
})
await safe('Busca por palavra-chave filtra resultados', async () => {
  const first = await page.locator('main ul > li button.text-left').first().innerText()
  const word = (first.normalize('NFD').replace(/[̀-ͯ]/g, '').match(/[A-Za-z]{6,}/g) || ['suporte'])[0]
  await page.fill('input[type="search"]', word)
  await page.waitForTimeout(300)
  const n = await countText(page)
  check('Busca por palavra-chave filtra resultados', n > 0 && n <= total, `"${word}" → ${n} de ${total}`)
  await page.fill('input[type="search"]', 'zzzzpalavrainexistentezzzz')
  await page.waitForTimeout(200)
  const none = await page.locator('text=Nenhuma oportunidade com esses filtros').count()
  check('Busca sem resultado mostra mensagem (sem inventar resultados)', none > 0)
  await page.fill('input[type="search"]', '')
})
await safe('Filtros avançados (UF, pontuação, valor, prazo, foco DF/federal)', async () => {
  await page.click('text=Mais filtros')
  const labels = ['Aderência mínima', 'Órgão / unidade', 'UF', 'Município', 'Modalidade', 'Selo', 'Valor mínimo (R$)', 'Valor máximo (R$)',
    'Publicado a partir de', 'Prazo de propostas até', 'Oferta TLS', 'Região', 'Atestados', 'Território (vendedor)', 'Tipo de registro', 'Buscas salvas']
  const missing = []
  for (const l of labels) if (!(await page.locator(`label:has-text("${l}"), div:has(> span:text-is("${l}"))`).count())) missing.push(l)
  check('Filtros avançados presentes', missing.length === 0, missing.join(', '))
  const ader = page.locator('label:has-text("Aderência mínima") select').first()
  const opcoes = await ader.locator('option').allInnerTexts()
  const cont = {}
  let todosOk = true
  for (const v of ['80', '60', '40']) {
    await ader.selectOption(v); await page.waitForTimeout(200)
    cont[v] = await countText(page)
    const notas = (await page.locator('main ul > li .num.text-2xl').allInnerTexts()).map(Number)
    if (!notas.every((x) => x >= Number(v))) todosOk = false
  }
  await ader.selectOption('80'); await page.waitForTimeout(200)
  const rotulos = await page.locator('main ul > li .num.text-2xl + div span').allInnerTexts()
  check('Filtro "Aderência mínima" (80+/60+/40+) respeitado em todos os cards',
    todosOk && cont['80'] <= cont['60'] && cont['60'] <= cont['40'] && cont['40'] <= total &&
      opcoes.join('|') === 'Qualquer|80+ alta prioridade|60+ analisar|40+ potencial indireto' && rotulos.every((r) => r === 'Alta prioridade'),
    `80+ ${cont['80']} · 60+ ${cont['60']} · 40+ ${cont['40']} de ${total}`)
  // valor mínimo digitado ("Outro valor…"): só sobram registros sem valor; "Ocultar sem valor" zera
  await page.locator('select[aria-label="Valor mínimo (atalhos)"]').first().selectOption('outro')
  await page.locator('input[aria-label="Valor mínimo (R$)"]').first().fill('999999999999')
  await page.waitForTimeout(250)
  const sobra = await page.locator('main ul > li').evaluateAll((els) => els.map((e) => e.innerText))
  const soSemValor = sobra.every((t) => /Valor (estimado|homologado): não informado/.test(t))
  await page.locator('input[aria-label="Ocultar sem valor"]').first().check()
  await page.waitForTimeout(200)
  check('Filtro de valor mínimo: sem valor continua; "Ocultar sem valor" remove', soSemValor && (await countText(page)) === 0,
    `${sobra.length} sem valor antes de ocultar`)
  await page.click('text=limpar filtros')
  await page.waitForTimeout(200)
  check('Limpar filtros restaura a listagem', (await countText(page)) === total)
})
await safe('Atalho R$ 10 mil: cards com valor ≥ 10 mil (ou sem valor) e painel por família acompanha', async () => {
  const lerValores = () => page.locator('main ul > li').evaluateAll((els) => els.map((e) => {
    const m = e.innerText.match(/Valor (?:estimado|homologado): (R\$\s?[\d.,]+|não informado)/)
    return m ? m[1] : ''
  }))
  const num = (v) => Number(v.replace(/[^\d,]/g, '').replace(',', '.'))
  // Esperado vem dos próprios dados exibidos: o atalho tira exatamente os cards com valor < 10 mil.
  // (a lista pagina de 50 em 50: a conta exata só vale quando todos os cards estão na tela)
  const antes = await lerValores()
  const abaixo = antes.filter((v) => v && v !== 'não informado' && num(v) < 10000).length
  const todosVisiveis = antes.length === total
  await page.locator('select[aria-label="Valor mínimo (atalhos)"]').first().selectOption('10000')
  await page.waitForTimeout(250)
  const n10 = await countText(page)
  const valores = await lerValores()
  const ok = valores.every((v) => v === 'não informado' || num(v) >= 10000)
  await page.locator('nav[aria-label="Navegação principal"] button', { hasText: 'Dashboard' }).click()
  await page.waitForSelector('section[aria-label="Oportunidades por família"]')
  const nota = await page.locator('section[aria-label="Oportunidades por família"]').innerText()
  const fam = page.locator('section[aria-label="Oportunidades por família"] li button:not([disabled])').first()
  const qtd = Number(((await fam.locator('span').nth(1).innerText()).split('·')[0]).replace(/\D/g, ''))
  await fam.click()
  await page.waitForSelector('text=/resultado\\(s\\) na base coletada/')
  const lista = await countText(page)
  if (!(await page.locator('button:has-text("Menos filtros")').count())) await page.click('text=Mais filtros')
  check('Atalho R$ 10 mil: cards com valor ≥ 10 mil (ou sem valor) e painel por família acompanha',
    ok && (todosVisiveis ? n10 === total - abaixo : (abaixo ? n10 < total : n10 <= total)) && lista === qtd && /valor mínimo/.test(nota), `${n10} de ${total} (${abaixo} abaixo de 10 mil); família: painel ${qtd} = lista ${lista}`)
  await page.locator('select[aria-label="Valor mínimo (atalhos)"]').first().selectOption('')
  await page.click('text=limpar filtros')
  await page.waitForTimeout(200)
})
await safe('Ordenação por prazo/valor/publicação', async () => {
  for (const v of ['prazo', 'valor', 'publicacao', 'score']) await page.locator('select:near(:text("Ordenar por"))').first().selectOption(v)
  check('Ordenação por prazo/valor/publicação', (await countText(page)) === total)
})
await shot(page, '02-oportunidades')

// 3. Detalhes
await safe('Detalhe com "Por que apareceu": ofertas (nome) ou família e termos', async () => {
  await page.locator('main ul > li button:has-text("Detalhes")').first().click()
  await page.waitForSelector('[role="dialog"]')
  const t = await page.locator('[role="dialog"]').innerText()
  const marks = await page.locator('[role="dialog"] section mark').count()
  const ok = /Por que apareceu/.test(t) && /(termo exato|marca \+ serviço|pela família)/.test(t) && marks > 0 &&
    /aderência/i.test(t) && /Coletado pelo Radar em/.test(t) && /PDFs não são lidos/.test(t) &&
    /Aderência técnica \/ urgência comercial\s*\d+\/100 · \d+\/100/.test(t) && /Relação com TLS/.test(t) && /Possível aderência a /.test(t) &&
    !/indispon[ií]vel no Brasil/i.test(t)
  check('Detalhe com "Por que apareceu": ofertas (nome) ou família e termos', ok, `${marks} termos destacados`)
  const access = await page.locator('[role="dialog"] a', { hasText: /Abrir no (Portal de Compras|PNCP)/ }).count()
  check('Botão de acesso direto também na tela de detalhes', access > 0)
  await shot(page, '03-detalhe')
})
await safe('CRM no detalhe: salvar no meu CRM, etapa, código da oportunidade/SC e histórico', async () => {
  const dlg = page.locator('[role="dialog"]')
  await dlg.locator('button:has-text("Salvar no meu CRM")').click()
  await dlg.locator('button:has-text("Salvar no CRM")').waitFor({ timeout: 5000 })
  await dlg.locator('[role="group"][aria-label="Etapa"] button:has-text("Qualificando")').click()
  await dlg.locator('label:has-text("Código da oportunidade / SC") input').fill('SC-TESTE-1')
  await dlg.locator('label:has-text("Valor do negócio") input').fill('250000')
  await dlg.locator('label:has-text("Observação") textarea').fill('Verificação funcional')
  await dlg.locator('button:has-text("Salvar no CRM")').click()
  await page.waitForSelector('text=Salvo.', { timeout: 5000 })
  await dlg.locator('input[aria-label="Nova nota"]').fill('Contato com o órgão (teste)')
  await dlg.locator('button:has-text("Adicionar nota")').click()
  await page.waitForTimeout(300)
  const t = await dlg.innerText()
  check('CRM no detalhe: salvar no meu CRM, etapa, código da oportunidade/SC e histórico',
    /Entrou no CRM/.test(t) && /Etapa: Novo → Qualificando/.test(t) && /Código da oportunidade: SC-TESTE-1/.test(t) && /Nota: Contato com o órgão/.test(t))
  await shot(page, '03b-detalhe-crm')
  await dlg.locator('button[aria-pressed]').first().click() // favoritar (estrela do cabeçalho)
  await page.keyboard.press('Escape')
  check('Detalhes fecham com Esc', (await page.locator('[role="dialog"]').count()) === 0)
})
await safe('Exportar Excel: baixa .xlsx com todas as oportunidades do filtro', async () => {
  await nav(page, 'Oportunidades')
  const btn = page.locator('button:has-text("Exportar Excel (")').first()
  const rotulo = await btn.innerText()
  const n = Number(rotulo.replace(/\D/g, ''))
  const [dl] = await Promise.all([page.waitForEvent('download', { timeout: 15000 }), btn.click()])
  const caminho = await dl.path()
  const { unzipSync, strFromU8 } = await import('fflate')
  const fs = await import('node:fs')
  const zip = unzipSync(new Uint8Array(fs.readFileSync(caminho)))
  const folha = strFromU8(zip['xl/worksheets/sheet1.xml'] || new Uint8Array())
  const linhas = (folha.match(/<row /g) || []).length
  check('Exportar Excel: baixa .xlsx com todas as oportunidades do filtro',
    /radar-tls-oportunidades-.*\.xlsx$/.test(dl.suggestedFilename()) && n > 0 && linhas === n + 1 && /Aderência \(0-100\)/.test(folha) && /Link no Radar/.test(folha),
    `${dl.suggestedFilename()} · ${n} oportunidades · ${linhas - 1} linhas`)
})
await safe('Filtros de atestados e território', async () => {
  await nav(page, 'Oportunidades')
  if (!(await page.locator('label:has-text("Atestados") select').count())) await page.click('text=Mais filtros')
  const sel = page.locator('label:has-text("Atestados") select').first()
  await sel.selectOption('algum'); await page.waitForTimeout(250)
  const nAt = await page.locator('text=Nenhuma oportunidade com esses filtros').count() ? 0 : await countText(page)
  const badges = await page.locator('main ul > li >> text=/^Atestado: (atende|próximo)$/').count()
  const cards = await page.locator('main ul > li button:has-text("Detalhes")').count()
  await sel.selectOption(''); await page.waitForTimeout(150)
  const terr = await page.locator('label:has-text("Território (vendedor)") select option').allInnerTexts()
  check('Filtros de atestados e território', (nAt === 0 || badges === cards) && terr.includes('(SEM DONO)'),
    `atende/próximo: ${nAt} · vendedores: ${terr.length - 2}`)
})
await safe('Link próprio da oportunidade: abre direto o detalhe, "Copiar link" e aviso de link inexistente', async () => {
  await nav(page, 'Oportunidades')
  await page.locator('main ul > li button:has-text("Detalhes")').first().click()
  await page.waitForSelector('[role="dialog"]')
  const idAberto = (await page.locator('[role="dialog"] header .font-mono').innerText()).trim()
  const hashAberto = await page.evaluate(() => decodeURIComponent(window.location.hash))
  await page.keyboard.press('Escape')
  const hashFechado = await page.evaluate(() => window.location.hash)
  // nova aba com o link: abre o mesmo detalhe
  const p2 = await newPage({ permissions: ['clipboard-read', 'clipboard-write'] })
  await p2.goto(`${BASE}#/oportunidades?id=${encodeURIComponent(idAberto)}`, { waitUntil: 'networkidle' })
  await p2.waitForSelector('[role="dialog"]', { timeout: 15000 })
  const idLink = (await p2.locator('[role="dialog"] header .font-mono').innerText()).trim()
  await p2.locator('[role="dialog"] button:has-text("Copiar link")').click()
  await p2.waitForSelector('[role="dialog"] button:has-text("Link copiado")', { timeout: 5000 })
  const copiado = await p2.evaluate(() => navigator.clipboard.readText())
  await p2.goto(`${BASE}#/oportunidades?id=nao-existe-123`, { waitUntil: 'networkidle' })
  await p2.reload({ waitUntil: 'networkidle' })
  await p2.waitForSelector('text=/não está na base publicada/', { timeout: 15000 })
  await p2.context().close()
  check('Link próprio da oportunidade: abre direto o detalhe, "Copiar link" e aviso de link inexistente',
    idLink === idAberto && hashAberto.endsWith(`?id=${idAberto}`) && !hashFechado.includes('id=') &&
      copiado.includes(`#/oportunidades?id=${encodeURIComponent(idAberto)}`),
    `${idAberto} · ${copiado.slice(copiado.indexOf('#'))}`)
})

// 4. CRM + persistência local + configuração comercial privada
await safe('CRM: funil, agenda, favoritos e persistência após recarregar (local)', async () => {
  await nav(page, 'CRM')
  await page.reload({ waitUntil: 'networkidle' })
  await nav(page, 'CRM')
  const main = page.locator('main')
  const t = await main.innerText()
  const coluna = await main.locator('[data-etapa="qualificando"] li').count()
  check('CRM: funil, agenda, favoritos e persistência após recarregar (local)',
    coluna === 1 && /SC-TESTE-1/.test(t) && /Acompanhamentos de hoje/.test(t) && /Pedidos do gestor/.test(t) && /Meus favoritos/.test(t),
    `qualificando: ${coluna}`)
  check('Aviso explícito de que o CRM local não é compartilhado', /somente neste navegador/.test(t))
  // adiar para hoje não existe: "amanhã" reagenda e a data muda no card
  await main.locator('[data-etapa="qualificando"] li button:has-text("+1 semana")').click()
  await page.waitForTimeout(200)
  const dataCard = await main.locator('[data-etapa="qualificando"] li').innerText()
  const [dl] = await Promise.all([page.waitForEvent('download', { timeout: 5000 }), page.click('button:has-text("Exportar CSV")')])
  check('CRM: reagendar acompanhamento e exportar CSV', /\d{2}\/\d{2}\/\d{4}/.test(dataCard) && /crm-radar-tls-.*\.csv$/.test(dl.suggestedFilename()))
  await shot(page, '04-crm')
  const kpiQual = await main.locator('text=Valor qualificado').locator('..').innerText()
  check('CRM: valor qualificado soma qualificando/proposta/negociação', /R\$\s*250\s*mil/.test(kpiQual), kpiQual.replace(/\s+/g, ' '))
  // lixo: sai do funil, aparece no lixo e volta
  await main.locator('[data-etapa="qualificando"] li button:text-is("lixo")').click()
  const dlgMotivo = page.locator('[role="alertdialog"][aria-label="Por que vai para o lixo"]')
  await dlgMotivo.locator('input[value="Valor baixo"]').check()
  await dlgMotivo.locator('button[type="submit"]').click()
  await page.waitForTimeout(200)
  const noFunil = await main.locator('[data-etapa="qualificando"] li').count()
  await main.locator('button:has-text("lixo (1)")').click()
  const naLixeira = await main.locator('[data-etapa="lixo"] li').count()
  await main.locator('[data-etapa="lixo"] li button:has-text("tirar do lixo")').click()
  await page.waitForTimeout(200)
  const voltou = await main.locator('[data-etapa="novo"] li:has-text("SC-TESTE-1")').count()
  check('CRM: lixo tira do funil e "tirar do lixo" volta para Novo', noFunil === 0 && naLixeira === 1 && voltou === 1,
    `funil ${noFunil} · lixo ${naLixeira} · novo ${voltou}`)
  // seleção múltipla: marca a coluna Novo inteira e move para Proposta; depois joga no lixo
  await main.locator('input[aria-label="Selecionar todas: Novo"]').check()
  const barra = main.locator('[role="toolbar"][aria-label="Ações nas selecionadas"]')
  const txtBarra = await barra.innerText()
  await barra.locator('select').selectOption('proposta')
  await page.waitForTimeout(250)
  const naProposta = await main.locator('[data-etapa="proposta"] li:has-text("SC-TESTE-1")').count()
  await main.locator('[data-etapa="proposta"] li:has-text("SC-TESTE-1") input[type="checkbox"]').check()
  await main.locator('[role="toolbar"] button:has-text("Jogar no lixo")').click()
  const dlg2 = page.locator('[role="alertdialog"][aria-label="Por que vai para o lixo"]')
  await dlg2.locator('input[aria-label="Outro motivo"]').fill('teste automatizado')
  await dlg2.locator('button[type="submit"]').click()
  await page.waitForTimeout(250)
  const noLixo2 = await main.locator('[data-etapa="lixo"] li:has-text("SC-TESTE-1")').count()
  const naProposta2 = await main.locator('[data-etapa="proposta"] li:has-text("SC-TESTE-1")').count()
  const motivoCard = await main.locator('[data-etapa="lixo"] li:has-text("SC-TESTE-1")').innerText()
  const resumo = await main.locator('[aria-label="Motivos do lixo"]').innerText()
  check('CRM: motivo obrigatório ao jogar no lixo, no card e no resumo do lixo',
    /Motivo: teste automatizado/.test(motivoCard) && /teste automatizado \(1\)/.test(resumo), resumo.replace(/\s+/g, ' '))
  check('CRM: seleção múltipla move de etapa e joga no lixo de uma vez', /1 selecionada/.test(txtBarra) && naProposta === 1 && noLixo2 === 1 && naProposta2 === 0,
    `${txtBarra.split('\n')[0]} · proposta ${naProposta} · lixo ${noLixo2}`)
  // endereço antigo continua funcionando
  await page.goto(`${BASE}#/acompanhamento`, { waitUntil: 'networkidle' })
  check('Endereço antigo #/acompanhamento abre o CRM', await page.locator('h1:text-is("CRM comercial")').count() === 1)
})
await safe('Configuração comercial privada: órgão prioritário marca e filtra', async () => {
  await nav(page, 'Oportunidades')
  const org = (await page.locator('main ul > li .font-medium.text-ink').first().innerText()).trim()
  await nav(page, 'CRM')
  await page.click('button:has-text("editar")')
  await page.locator('textarea').last().fill(`priority_orgs:\n  - ${org}\n\npartners:\n  - EXEMPLO\n\nvendor_notes:\n  Cisco: "nota de teste"`)
  await page.click('button:has-text("Salvar configuração")')
  await page.waitForSelector('text=Configuração salva.')
  await nav(page, 'Oportunidades')
  await page.locator('button[aria-pressed]', { hasText: 'Órgãos prioritários' }).click()   // atalho (chip) ao lado de SOC e Favoritos
  await page.waitForTimeout(200)
  const n = await countText(page)
  const badge = await page.locator('main ul > li >> text=Órgão prioritário').count()
  check('Configuração comercial privada: órgão prioritário marca e filtra', n > 0 && badge > 0, `"${org}" → ${n}`)
  await page.click('text=limpar filtros')
})

// 5. Radar de Atas
await safe('Radar de Atas: aviso de adesão indicativa e filtros', async () => {
  await nav(page, 'Radar de Atas')
  await page.waitForSelector('text=Radar de Atas.')
  const t = await page.locator('main').innerText()
  const filters = ['Vigência', 'Adesão', 'Órgão gerenciador', 'Aderência mínima', 'Família', 'Selo', 'Valor mínimo (R$)']
  const missing = filters.filter((f) => !t.includes(f))
  check('Radar de Atas: aviso de adesão indicativa e filtros', /indicativo/.test(t) && missing.length === 0, missing.join(', '))
  await page.locator('label:has-text("Vigência") select').selectOption('')
  await page.waitForTimeout(200)
  const cards = await page.locator('main ul > li').count()
  if (cards > 0) {
    const ct = await page.locator('main ul > li').first().innerText()
    check('Card de ata: vigência, fornecedor, situação de adesão (sem afirmar elegibilidade)',
      /Vigência:/.test(ct) && /Fornecedor:/.test(ct) && /(adesão|Ata encerrada)/i.test(ct))
    await page.locator('main ul > li button:has-text("Detalhes e documentos")').first().click()
    const dt = await page.locator('[role="dialog"]').innerText()
    check('Detalhe da ata: datas de vigência e ressalva legal (art. 86)', /Fim da vigência/.test(dt) && /art\. 86/.test(dt))
    await page.keyboard.press('Escape')
  } else {
    check('Radar de Atas sem atas: mensagem honesta (sem dados inventados)',
      (await page.locator('text=Nenhuma ata com esses filtros').count()) > 0, 'base sem atas nesta execução')
  }
  await shot(page, '04-atas')
})

// 5b. Filtro SOC: chip com contador em Oportunidades e Atas (a base pode não ter nenhum registro SOC: o
// teste vale com 0 ou N; a marca de SOC só existe na classificação privada)
await safe('Filtro SOC: chip com contador nas duas páginas; liga, mostra o total ou o aviso de zero; desliga', async () => {
  for (const [pagina, vazio] of [['Oportunidades', 'Nenhum registro SOC com esses filtros'], ['Radar de Atas', 'Nenhuma ata SOC com esses filtros']]) {
    await nav(page, pagina)
    await page.waitForSelector('main'); await page.waitForTimeout(300)
    // testes anteriores deixam filtros ligados (ex.: Vigência "Todas" em Atas): volta ao padrão para que
    // "só o SOC ligado" seja verdade quando a base não tem registro SOC
    const restaurar = page.locator('main button:has-text("restaurar filtros")')
    if (await restaurar.count()) { await restaurar.first().click(); await page.waitForTimeout(200) }
    const chip = page.locator('button[aria-pressed]', { hasText: /^SOC/ })
    const atalhos = await page.locator('[aria-label="Atalhos de filtro"] button').allInnerTexts()
    const n = Number((await chip.innerText()).replace(/\D/g, '') || 0)
    const antes = await chip.getAttribute('aria-pressed')
    await chip.click()
    await page.waitForTimeout(200)
    const ligado = await chip.getAttribute('aria-pressed')
    const t = await page.locator('main').innerText()
    const coerente = n === 0 ? t.includes(vazio) && !/limpar outros filtros/.test(t)   // só o SOC ligado: não há outros filtros para limpar
      : (await page.locator('main ul > li').count()) > 0 && (pagina !== 'Oportunidades' || (await countText(page)) === n)   // contador = total mostrado
    await chip.click()
    await page.waitForTimeout(200)
    const depois = await chip.getAttribute('aria-pressed')
    check(`Filtro SOC (${pagina}): chip ao lado de Órgãos prioritários e Favoritos, liga e desliga`,
      atalhos.length === 3 && /^SOC/.test(atalhos[0]) && antes === 'false' && ligado === 'true' && depois === 'false' && coerente,
      `contador ${n}; atalhos: ${atalhos.map((x) => x.replace(/\s+/g, ' ')).join(' | ')}`)
  }
})

// 5c. Selos e "Por que é SOC" (só quando a base tem registro SOC; o teste anterior cobre o caso zero)
await safe('Filtro SOC: selo no card, só-SOC sem nota nem estrela, bloco "Por que é SOC" no detalhe', async () => {
  await nav(page, 'Oportunidades')
  await page.waitForSelector('main')
  await page.waitForTimeout(300)
  const chip = page.locator('button[aria-pressed]', { hasText: /^SOC/ })
  if (Number((await chip.innerText()).replace(/\D/g, '') || 0) === 0) { check('Filtro SOC: selos e bloco "Por que é SOC" (base sem registro SOC nesta execução)', true); return }
  await chip.click()
  await page.waitForTimeout(300)
  const cards = page.locator('main ul > li')
  const todos = await cards.count()
  const comSelo = await cards.filter({ hasText: /SOC/ }).count()
  const soSoc = cards.filter({ has: page.locator('[data-soc="so_soc"]') })
  const nSo = await soSoc.count()
  let semNota = true
  if (nSo) {
    const t = await soSoc.first().innerText()
    semNota = !/Aderência TLS/.test(t) && (await soSoc.first().locator('button[aria-pressed]').count()) === 0 && /fora do portfólio TLS/.test(t)
  }
  await cards.filter({ hasText: /SOC/ }).first().locator('button:has-text("Detalhes")').click()
  const dlg = page.locator('[role="dialog"]')
  const bloco = dlg.locator('[data-bloco="por-que-soc"]')
  const txt = (await bloco.innerText()).replace(/\s+/g, ' ')
  const ordem = await dlg.evaluate((d) => { const h = [...d.querySelectorAll('section h3')].map((x) => x.textContent.trim()); return h.indexOf('Por que é SOC') - h.indexOf('Por que apareceu') })
  await shot(page, '06-soc-detalhe')
  check('Filtro SOC: selo no card, só-SOC sem nota nem estrela, bloco "Por que é SOC" no detalhe',
    comSelo === todos && semNota && /Termos encontrados/.test(txt) && /Fonte:/.test(txt) && ordem === 1,
    `${todos} cards com SOC (${nSo} só-SOC) · bloco: ${txt.slice(0, 110)}`)
  await page.keyboard.press('Escape')
  await shot(page, '06-soc-lista')
  await chip.click()
})

// 5d. Atalhos não contam em "Mais filtros (N)"; "limpar outros filtros" só com outro filtro; detalhe só-SOC sem a nota 0–100
await safe('Filtro SOC: "Mais filtros" sem o chip, "limpar outros filtros" só com outro filtro, detalhe só-SOC sem rodapé da nota', async () => {
  const chip = page.locator('button[aria-pressed]', { hasText: /^SOC/ })
  const ok = []
  for (const [pagina, vazio] of [['Oportunidades', 'Nenhum registro SOC com esses filtros'], ['Radar de Atas', 'Nenhuma ata SOC com esses filtros']]) {
    await nav(page, pagina)
    await page.waitForSelector('main'); await page.waitForTimeout(300)
    await page.fill('input[type="search"]', '')
    if ((await chip.getAttribute('aria-pressed')) === 'true') await chip.click()
    await chip.click(); await page.waitForTimeout(200)
    const maisSoc = pagina === 'Oportunidades' ? await page.locator('button:has-text("Mais filtros")').first().innerText() : ''
    await page.fill('input[type="search"]', 'zzzzpalavrainexistentezzzz'); await page.waitForTimeout(300)
    const t = await page.locator('main').innerText()
    const maisQ = pagina === 'Oportunidades' ? await page.locator('button:has-text("Mais filtros")').first().innerText() : ''
    const botao = await page.locator('button:has-text("limpar outros filtros")').count()
    ok.push(t.includes(vazio) && botao === 1 && (pagina !== 'Oportunidades' || (!/\(\d+\)/.test(maisSoc) && /\(1\)/.test(maisQ))))
    await page.locator('button:has-text("limpar outros filtros")').click(); await page.waitForTimeout(300)
    ok.push((await page.locator('input[type="search"]').first().inputValue()) === '' && (await chip.getAttribute('aria-pressed')) === 'true')
    await chip.click(); await page.waitForTimeout(200)
  }
  // detalhe: só-SOC sem rodapé "Nota 0–100", com termo de SOC destacado no objeto; registro com oferta TLS mantém o rodapé
  await nav(page, 'Oportunidades')
  await page.waitForSelector('main'); await page.waitForTimeout(300)
  let detalhe = 'sem registro só-SOC nesta base'
  if (Number((await chip.innerText()).replace(/\D/g, '') || 0) > 0) {
    await chip.click(); await page.waitForTimeout(300)
    const so = page.locator('main ul > li').filter({ has: page.locator('[data-soc="so_soc"]') })
    const nSo = await so.count()
    if (nSo) {
      let rodapes = 0, comMarca = 0   // o termo pode estar só num item: basta um registro com termo destacado no objeto
      for (let i = 0; i < nSo; i++) {
        await so.nth(i).locator('button:has-text("Detalhes")').click()
        const dlg = page.locator('[role="dialog"]')
        rodapes += await dlg.locator('text=Nota 0–100').count()
        if ((await dlg.locator('p.whitespace-pre-line mark').count()) > 0) comMarca++
        await page.keyboard.press('Escape')
      }
      ok.push(rodapes === 0 && comMarca > 0)
      detalhe = `${nSo} só-SOC: rodapé em ${rodapes}, termo destacado no objeto em ${comMarca}`
    }
    await chip.click(); await page.waitForTimeout(200)
  }
  check('Filtro SOC: "Mais filtros" sem o chip, "limpar outros filtros" só com outro filtro, detalhe só-SOC sem rodapé da nota',
    ok.every(Boolean), `${ok.join('/')} · ${detalhe}`)
})

// 6. Celular
await safe('Celular: sem rolagem horizontal, menu e navegação funcionam', async () => {
  const m = await newPage({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true })
  await m.goto(BASE, { waitUntil: 'networkidle' })
  await m.waitForSelector('text=Radar de Demanda Pública')
  const w1 = await m.evaluate(() => document.documentElement.scrollWidth)
  await m.click('[aria-label="Menu"]')
  await m.locator('header nav button', { hasText: 'Oportunidades' }).last().click()
  await m.waitForSelector('text=/resultado\\(s\\) na base coletada/')
  const w2 = await m.evaluate(() => document.documentElement.scrollWidth)
  check('Celular: sem rolagem horizontal, menu e navegação funcionam', w1 <= 390 && w2 <= 390, `largura ${w1}/${w2}px`)
  await shot(m, '05-celular')
})

// 7. Falha de dados → mensagem clara (não tela vazia)
await safe('Sem dados publicados: mensagem clara em vez de tela vazia', async () => {
  const e = await newPage({}, false) // erro 404 aqui é proposital
  await e.route('**/data/meta.json', (r) => r.fulfill({ status: 404, body: 'not found' }))
  await e.goto(BASE, { waitUntil: 'networkidle' })
  const ok = await e.locator('text=Não foi possível carregar os dados').count()
  check('Sem dados publicados: mensagem clara em vez de tela vazia', ok > 0)
})

check('Nenhum erro de JavaScript no navegador', errors.length === 0, errors.slice(0, 3).join(' | '))
await browser.close()
const failed = results.filter((r) => !r.ok)
console.log(`\n${results.length - failed.length}/${results.length} verificações passaram`)
process.exit(failed.length ? 1 : 0)
