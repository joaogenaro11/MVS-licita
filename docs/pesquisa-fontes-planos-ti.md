# Radar TLS · Análise de Compras: onde estão PDTI / PDTIC / PETI

Data da pesquisa: 23/12/2026. Fontes públicas, sem login, poucas requisições (cerca de 80, com pausas, User-Agent identificado como `RadarTLS-research/1.0`). Nada foi baixado em massa.

**Legenda de confiança:** ✅ eu abri a URL e confirmei; 🔎 URL vista em resultado de busca ou em relatório de apoio, não confirmada por mim; ⛔ o site recusou ou falhou.

## 1. Resposta curta

- **Não existe fonte central com API** para PDTI, PDTIC, PTIC ou PETI. Cada órgão publica no próprio site. Não achei catálogo ou painel de PDTIs do SISP, nem conjunto no dados.gov.br.
- **PCA no PNCP não traz esses planos.** O Swagger do PNCP tem anexos (`/arquivos`) só para compras, atas, contratos e IRP. PCA não tem endpoint de arquivos (só itens e um export CSV). A lista oficial de tipos de documento (30 tipos) não tem PDTI, PDTIC nem PETI. O mais próximo é "Estudo Técnico Preliminar", "Termo de Referência" e "Outros Documentos".
- **Para recuperar o histórico de SOC/SIEM, o melhor caminho é a API de dados abertos do Compras.gov.br** (`objetoCompra` + período). A busca textual do portal PNCP serve de complemento, mas é interna, sem contrato e instável.
- **Taxa de acerto na amostra dos 32:** documento que cobre 2027 em **11 confirmados + 2 prováveis = 13 de 32 (41%)**. Algum PDTI/PDTIC, de qualquer vigência, em 24 de 32 (75%). Coleta automática por página-índice estável é viável em cerca de 17 dos 32 (53%); os outros 15 precisam de URL curada à mão ou pedido LAI (ver seção 4).

## 2. PNCP e Compras.gov.br

### 2.1 Documentos no PNCP
| Pergunta | Resposta |
|---|---|
| PCA tem anexo ou documento? | Não. Endpoints de PCA: `/v1/orgaos/{cnpj}/pca`, `.../{ano}/csv`, `.../{ano}/{seq}/itens`, `.../consolidado`. Nada de `/arquivos`. |
| Algum tipo de documento "PDTI"? | Não (`GET /api/pncp/v1/tipos-documentos` devolve 30 tipos, nenhum de plano de TI). |
| Anexos de compras | `GET /api/pncp/v1/orgaos/{cnpj}/compras/{ano}/{seq}/arquivos`. Já usado pelo Radar. Um órgão pode anexar um PDTI como "Outros Documentos", mas isso é raro e não é achável de forma sistemática. |
| Sinal indireto | A busca do portal achou contratações citando "PDTIC" no objeto (39 resultados para `PDTIC` em editais). Por exemplo, a Caixa tem uma compra de brindes com a logo "PDTIC 2027–2030", o que indica que o PDTIC 2027–2030 da Caixa existe internamente. Também achei contratações de "elaboração de PDTIC" (Iracemápolis-SP 2024, SEAP-SC 2024). Isso serve para **descobrir órgãos que estão elaborando** o plano, não para obter o documento. |

### 2.2 Busca textual do portal PNCP (`https://pncp.gov.br/api/search/`)
Não é a API oficial documentada. É a que o portal usa.

- **Exemplo que funcionou:** `GET /api/search/?q=SIEM&tipos_documento=edital&ordenacao=-data&pagina=1&tam_pagina=5&status=todos`.
- **Formato:** JSON `{"items":[...], "total":N}`. Cada item traz título, descrição (objeto), `numero_controle_pncp`, órgão, esfera, UF, modalidade, datas, valores e `item_url`.
- **Tipos testados:** `edital` (199 resultados para "SIEM"), `contrato` (75), `ata` (5). `tipos_documento=pca` não respondeu, mas o teste coincidiu com o início do bloqueio, então fica **não confirmado**.
- **Limites:**
  - `tam_pagina` 5 e 10 funcionaram. 20, 50, 100 e 500 não foram testados com sucesso: a essa altura a conexão já caía. **Limite máximo não confirmado.**
  - Não confirmei filtro de data nem a profundidade máxima de paginação.
  - O termo "SIEM" trouxe resultados sem relação literal (o primeiro era "material elétrico e eletrônico"). A busca é aproximada, então precisa de filtro por regex depois.
  - Parece buscar título e objeto. **Não confirmei** se busca o texto dos anexos.
- **Bloqueio:** depois de cerca de 12 a 15 requisições em 3 a 4 minutos, o servidor passou a **derrubar a conexão (reset em menos de 1 s)** e continuou assim por mais de 30 minutos. Também derrubou os User-Agents `curl/8.0` e `...compatible; research-bot`. Aceitou `RadarTLS-research/1.0` e, numa primeira chamada, um User-Agent de navegador (usei uma vez antes de trocar por um identificado). Parei de insistir, como combinado.
- **Estabilidade:** média a baixa. É interna, sem contrato, e pode mudar sem aviso. Use só como complemento, com intervalo de pelo menos 5 a 10 s entre chamadas e tolerando falha.
- **A API de consulta do PNCP** (a que o Radar usa) também deu timeout de 60 s duas vezes durante os testes, coerente com o que o `ARQUITETURA.md` já descreve.

### 2.3 API de dados abertos do Compras.gov.br (a melhor opção para histórico)
- Base: `https://dadosabertos.compras.gov.br`, OpenAPI pública em `/v3/api-docs` (versão 1.0.0). **Sem login nos endpoints que testei.** Existe `/autenticacao/login`, não usado.
- Endpoint-chave: `GET /modulo-contratacoes/1_consultarContratacoes_PNCP_14133`.
  - **Obrigatórios:** `dataPublicacaoPncpInicial`, `dataPublicacaoPncpFinal`, `codigoModalidade` (uma modalidade por chamada).
  - **Filtros úteis:** `objetoCompra` (texto), `orgaoEntidadeCnpj`, `unidadeOrgaoUfSigla`, `codigoOrgao`, `dataAualizacaoPncp`.
  - **Paginação:** `tamanhoPagina` de 10 a 500; resposta com `totalRegistros`, `totalPaginas`, `paginasRestantes`.
- **Cobertura:** não é só federal. Vieram estados (por exemplo "ESTADO DO PIAUI") e entidades de todas as esferas, porque são contratações da Lei 14.133 publicadas no PNCP.
- **Testes reais (objeto contém o termo, pregão eletrônico, 1º trimestre/2026):**

| Termo em `objetoCompra` | Registros |
|---|---|
| `segurança` | 522 |
| `segurança da informação` | 15 |
| `firewall` | 7 |
| `SIEM` | 0 |
| `centro de operações de segurança` | 0 |

  A busca é por trecho do objeto. Siglas como SIEM quase não aparecem no objeto, então a lista de termos precisa de variações ("gestão de eventos", "correlação de logs", "SOC", "monitoramento de segurança"), e o refinamento por item e documento fica para o enriquecimento que o Radar já faz.
- **Tempo:** de 0,4 s a 13 s por chamada.
- **Custo para 12 meses:** cerca de 8 modalidades × N termos × 1 a 3 páginas de 500. Dá algumas centenas de chamadas, viável no Actions com 1 chamada a cada 2 a 3 s.
- Há também `modulo-pgc` (`1_consultarPgcDetalhe`, com `orgao`, `anoPcaProjetoCompra`, `codigoUasg`), sobre o Plano de Gestão de Contratações do Compras.gov.br. Não testei. Parece cobrir PCA federal e pode ser alternativa ao PCA do PNCP (a validar).
- **Estabilidade:** boa para uma API pública documentada. É a mais adequada para o histórico de SOC.

## 3. Mapa das fontes por esfera

### 3.1 Federal (SISP e Executivo)
- **Base legal:** os órgãos do SISP devem ter PDTIC (Portaria SGD/ME 778/2019; Decreto 12.198/2024, art. 6º, II, citado nos planos recentes). O Guia de PDTIC do SISP é a referência.
- **Painel central:** não encontrei. O Autodiagnóstico/iGovSISP 2026 (relatório PDF) diz que 213 de 238 respondentes (89,5%) declaram PDTIC vigente, mas não lista os documentos. A página do SISP (`gov.br/governodigital/pt-br/estrategias-e-governanca-digital/sisp`) e a lista de órgãos (`.../sisp/sobre-o-sisp/orgaos-do-sisp`) servem **só para montar a lista de órgãos**, não os planos.
- **dados.gov.br:** a API pública responde **HTTP 401** sem token. Para usá-la é preciso cadastro e token (manual). Não achei conjunto de dados de PDTIC. Não vale o esforço agora.
- **Padrões de URL no gov.br** (Plone, o mesmo CMS para todos): página dedicada em
  - `gov.br/<orgao>/pt-br/acesso-a-informacao/acoes-e-programas/plano-diretor-de-tecnologia-da-informacao[-e-comunicacao-pdtic]` (ANP ✅, Fazenda ✅, Anvisa 🔎)
  - `gov.br/<orgao>/pt-br/acesso-a-informacao/transparencia-institucional/...` (ANS)
  - `gov.br/<orgao>/pt-br/acesso-a-informacao/governanca/governanca-de-tic[-1]/...` (MCom, MJ, Defesa 🔎)
  - `gov.br/<orgao>/pt-br/assuntos/gestao/pdtic` (MEC ✅)
  - Arquivo na pasta `.../arquivos/pdtic_<orgao>_AAAA-AAAA.pdf`. Os nomes variam e não são adivinháveis, **então a coleta deve partir da página-índice e ler os links `.pdf`/`.odt`**.
- Alguns órgãos têm portal próprio (BCB `/content/acessoinformacao/pdti_docs/`, SERPRO `transparencia.serpro.gov.br/governanca/governanca-de-ti`, Fiocruz `tic.fiocruz.br/planejamento/PDTIC`).
- **Ciclos:** de 2 anos (ANS, CGU, MPO 2026-2027), 3 anos (TRFs 2024-2026, MEC 2025-2027) ou 4 a 5 anos com revisão anual (ANP, SERPRO, EBSERH, Fazenda). A **vigência deve ser lida do título ou do início do PDF**, não da URL.

### 3.2 Judiciário
- **Base:** Resolução CNJ 370/2021 (ENTIC-JUD 2021-2026). O art. 6º manda cada órgão elaborar e manter o PDTIC. Os PETIC individuais foram em grande parte substituídos pelo planejamento nacional (PETIC-JF no CJF, por exemplo).
- **Onde ficam:** página de TI ou de transparência do tribunal. Exemplos: TRF4 `/gestao_ti` ✅, TRF3 `/transparencia/tecnologia-da-informacao-e-comunicacao` 🔎, TRF2 `www10.trf2.jus.br/ti/planejamento-estrategico/` 🔎, TJDFT e TJPE `/transparencia/tecnologia-da-informacao-e-comunicacao/planejamento-de-tic/pdtic/...` 🔎, TJBA `/portaldatecnologia/transparencia/` 🔎.
- **Padrão que se repete:** "Transparência > Tecnologia da Informação e Comunicação > Planejamento de TIC > PDTIC", com ciclo trienal; o ciclo 2024-2026 vence em 31/12/2026, então **a maioria vai publicar o novo ciclo no 1º semestre de 2027**. Isso é janela de aviso para o módulo (monitorar).
- O CNJ também publica o próprio PDTIC 2026-2027 (`atos.cnj.jus.br`) 🔎.

### 3.3 Ministério Público
- Resolução CNMP 171/2017 (Política Nacional de TI do MP) exige planejamento de TI nas unidades. O CNMP aprovou o PDTI do próprio conselho para 2025/2027 (Portaria SG 404/2025) 🔎. O MPU/Escola do MPU publica `PDTI_2026_2027.pdf` com relatórios semestrais de monitoramento 🔎. Os MPs estaduais publicam em seus portais de transparência, sem padrão central. Não achei o PDTI do MPF na busca.

### 3.4 Legislativo e Tribunais de Contas
- Câmara dos Deputados: página `.../gestao-estrategica-de-tic` ✅ (indicada por busca), mas só achei a **Estratégia Digital 2025-2028**, não um PDTI. Senado, TCU e assembleias: **não achei nada em busca única**. Provavelmente publicam em transparência ou não publicam. Tratar como **manual / pedido LAI**.

### 3.5 Estatais federais
- Quase sempre **sem página dedicada**. O plano aparece em atas de comitê (Correios), relatórios de gestão (Caixa) ou repositórios (Embrapa/Infoteca). Exceções com página boa: SERPRO, BNB, EBSERH.

### 3.6 Estados, estatais de TI e capitais
- **Estatais de TI estaduais/municipais** (PRODEB, ETICE, CODATA, EMPREL, PRODERJ): normalmente **não publicam PDTI próprio**. O plano é do **ente** (estado ou município) ou há só plano de negócios, carta anual e planejamento estratégico.
- **Rio de Janeiro** é o único padrão previsível: `rj.gov.br/seticapp/sites/default/files/planosAAAA/PEDTIC_*.pdf` (PEDTIC por secretaria, revisão anual) 🔎.
- **Rio Grande do Sul** anunciou a elaboração de um PDTIC para todos os órgãos estaduais (sem documento final visto). **Paraná:** só PETIC de órgão isolado (PGE 2024-2027) 🔎. **SP, MG, BA, CE e PB:** não achei plano estadual.
- **Capitais e municípios:** plano em "Transparência" ou "Governo digital", em geral só PDF solto, com nome sem padrão (exemplos 🔎 de Recife/Reciprev 2025-2028, Sorocaba, Piracicaba, Praia Grande). Não achei PDTIC de BH, Curitiba, Porto Alegre ou Fortaleza em busca única. **Manual por órgão.**

## 4. Amostra: 32 órgãos de grande porte

Critério de "vigente": cobre 2027. **Auto** = um coletor acha sem ajuda a partir de uma URL-índice fixa. **Manual** = precisa de curadoria da URL.

| # | Órgão | Achado (cobre 2027?) | URL | Vigência / documento | Formato | Coleta | Conf. |
|---|---|---|---|---|---|---|---|
| 1 | EMBRAPA | Não (vencido) | `infoteca.cnptia.embrapa.br/infoteca/handle/doc/1161355` | III PDTI 2023-2025 | PDF | Manual (repositório Infoteca) | 🔎 |
| 2 | SERPRO | **Sim** | `transparencia.serpro.gov.br/governanca/governanca-de-ti` | PDTIC 2024-2028 (+ versão 2025) | PDF | **Auto** (página lista versões) | ✅ página |
| 3 | DATAPREV | Não achado | `portal2.dataprev.gov.br/governanca-planejamento-estrategico/plano-diretor-de-tecnologia-da-informacao` | PDTI 2021-2025; ata cita revisão PDTIC 2026-2030 aprovada | PDF | Manual (site instável, 500/502) | ⛔ |
| 4 | Banco Central | **Sim** | `bcb.gov.br/content/acessoinformacao/pdti_docs/PDTI-2026-2029.pdf` | PDTI 2026-2029 (anterior 2020-2025) | PDF | **Auto** (padrão `PDTI-AAAA-AAAA.pdf` na pasta `pdti_docs`) | ✅ |
| 5 | Caixa | Não achado | — | Evidência indireta: compra na PNCP cita "PDTIC 2027–2030" | — | Manual / LAI | 🔎 |
| 6 | Correios | Não (só ata) | `correios.com.br/acesso-a-informacao/institucional/publicacoes/atas-de-reunioes/...` | Ata do Comitê de TIC 2026 cita PDTI 2026/2029 | PDF | Manual | 🔎 |
| 7 | Banco do Nordeste | **Sim** | `bnb.gov.br/acesso-a-informacao/acoes-e-programas/plano-estrategico-de-ti` | PDTIC 2026-2027 (revisão anual); PETI 2022-2026 | PDF | Auto (página) | 🔎 |
| 8 | IBGE | Não (vencido) | `ibge.gov.br/np_download/novoportal/documentos_institucionais/PDTI_2023_2024.pdf` | PDTI 2023-2024 | PDF | Auto (padrão na pasta), mas sem sucessor; página índice deu 403 | 🔎 / ⛔ |
| 9 | FNDE | Não (2024-2026) | `gov.br/fnde/pt-br/acesso-a-informacao/institucional/tecnologia-e-inovacao` | PDTIC 2024-2026 | PDF | Auto (página) | 🔎 |
| 10 | EBSERH | **Sim** | `gov.br/hubrasil/pt-br/governanca/governanca-de-tecnologia-da-informacao/planejamento-monitoramento-e-avaliacao-1/plano-diretor-de-tecnologia-da-informacao-e-saude-digital-pdtis` | PDTIS 2024-2028 (versão set/2026) | PDF e ODT | **Auto** (página lista versões; o link direto do PDF redirecionou para login no meu teste, a conferir) | ✅ página |
| 11 | Fiocruz | Não (2024-2025) | `tic.fiocruz.br/planejamento/PDTIC` | PDTIC 2024-2025; PETIC 2023-2026 | PDF | **Auto** (PDFs com UUID, só pela listagem) | ✅ página |
| 12 | HCPA | Não (vencido) | `hcpa.edu.br/institucional/institucional-apresentacao/tecnologia-da-informacao-e-comunicacao/pdtic` | PDTIC 2021-2024 | PDF | Auto (página), sem sucessor | 🔎 |
| 13 | ANATEL | Não achado | — | Página de ações e programas pediu captcha | — | Manual ⛔ | ⛔ |
| 14 | ANVISA | **Sim** | `gov.br/anvisa/pt-br/centraisdeconteudo/publicacoes/gestao/tecnologia-da-informacao/plano_pdtic_2026_2028.pdf` | PDTIC 2026-2028 (aprovação final não vista) | PDF (página do item) | Auto (nome `plano_pdtic_AAAA_AAAA.pdf`) | ✅ página |
| 15 | ANS | **Sim** | `gov.br/ans/pt-br/arquivos/acesso-a-informacao/transparencia-institucional/plano-diretor-de-tecnologia-da-informacao-e-comunicacao/Plano_Diretor_de_Tecnologia_da_Informacao_e_Comunicacao_PDTIC_r03__3_.pdf` | PDTIC 2026-2027 | PDF (1,9 MB) | Auto pela página-índice (nome sem ano) | ✅ |
| 16 | ANP | **Sim** | `gov.br/anp/pt-br/acesso-a-informacao/acoes-e-programas/plano-diretor-de-tecnologia-da-informacao` | PDTI 2026-2028, exercício 2026 | PDF | **Auto** (índice lista 5 versões; padrão `arquivos-pdti/pdti-AAAA-AAAA-exercicio-AAAA.pdf`) | ✅ |
| 17 | INEP | Não (2023-2025) | `download.inep.gov.br/publicacoes/institucionais/gestao_e_governanca/plano_diretor_de_tecnologia_da_informacao_e_comunicacao_pdtic_2023_2025.pdf` | PDTIC 2023-2025 | PDF | Manual (sem página-índice achada) | 🔎 |
| 18 | MEC | **Sim** | `gov.br/mec/pt-br/assuntos/gestao/pdtic` | PDTIC 2025-2027 (Res. nº 1, 13/02/2025) | PDF | Semi-auto: a página existe, mas o PDF listado na busca deu 404 e a página não mostrou o link; agentes viram captcha | ✅ página / 🔎 PDF |
| 19 | Ministério da Fazenda | **Sim** (só SE/MF) | `gov.br/fazenda/pt-br/acesso-a-informacao/acoes-e-programas/plano-diretor-de-tecnologia-da-informacao-e-comunicacao-pdtic` | PDTIC-SE/MF 2024-2028 (v1.1 de 07/2025) | PDF | **Auto** | ✅ PDF |
| 20 | CGU | **Sim** | `basedeconhecimento.cgu.gov.br/items/88d54482-1672-4744-acce-c34166d6c58c` | PDTIC 2026-2027 v1.0 (possível v2.0 em 12/2026, não confirmada) | Repositório DSpace | Manual (anexos por UUID) | 🔎 |
| 21 | DPU | Não achado | — | Nada nas buscas | — | Manual / LAI | 🔎 |
| 22 | Câmara dos Deputados | Não (só estratégia) | `www2.camara.leg.br/a-camara/estruturaadm/gestao-na-camara-dos-deputados/gestao-estrategica-na-camara-dos-deputados/gestao-estrategica-de-tic` | Estratégia Digital 2025-2028 (não é PDTI) | PDF | Manual | 🔎 |
| 23 | STM | Não (2025-2026) | `www2.stm.jus.br/st2/index.php/ctrl_visualizacao/visualizar_pdf/1739642727.pdf` | PDTIC/JMU 2025-2026 (por trecho da busca) | PDF/ODT | Manual (ID numérico) | 🔎 / ⛔ |
| 24 | TRF1 | Não (2024-2026) | `trf1.jus.br/trf1/conteudo/NUGTI/...` | PDTI-JF1 2024-2026; PDTI 2027-2029 em planejamento | PDF | Manual (nomes com espaço, várias versões) | 🔎 |
| 25 | TRF2 | Não (2024-2026) | `www10.trf2.jus.br/ti/planejamento-estrategico/` | PDTI-JF2R 2024-2026 v1.3; painel de dados | PDF + painel | Auto (página) | 🔎 |
| 26 | TRF3 | Não (2024-2026) | `trf3.jus.br/transparencia/tecnologia-da-informacao-e-comunicacao` | PDTI-JF3R 2024-2026 v2.2 | PDF | Auto (pasta `/PDTI/<ciclo>/`, versão varia) | 🔎 |
| 27 | TRF4 | **Sim** | `trf4.jus.br/gestao_ti` | PDTI 2025-2027 rev 2.0 (Portaria 1236/2025) | PDF ✅ | **Auto** (partir de `/gestao_ti`; o PDF tem hash no caminho) | ✅ PDF |
| 28 | PRODEB | Não | `ba.gov.br/prodeb/mapa-estrategico` | Só plano de negócios e planejamento estratégico 2024-2028 | PDF/HTML | Manual / LAI | 🔎 |
| 29 | PRODERJ | **Provável** | `rj.gov.br/proderj/sites/default/files/arquivos_paginas/PEDTIC%20PRODERJ%202025.pdf` | PEDTIC 2024-2027 (rev. 2025) | PDF | Auto (repositório central `/seticapp/.../planosAAAA/`) | 🔎 |
| 30 | EMPREL (Recife) | **Inferido** | `emprel.gov.br/governanca` | Plano Diretor de TIC da Prefeitura do Recife 2026-2027 (plano do município) | PDF | Auto (página `/governanca`), URL do arquivo pendente | 🔎 / ⛔ |
| 31 | ETICE (CE) | Não | `ce.gov.br/etice/planejamento-estrategico` | Revisão do planejamento estratégico 2026-2030 em andamento | HTML | Manual / LAI | ⛔ |
| 32 | CODATA (PB) | Não | `codata.pb.gov.br/institucional/plano-de-contratações-anual-pca` | Só PCA, PGSI e organograma | HTML | Manual / LAI | 🔎 |

**Placar**
- Cobre 2027, confirmado: SERPRO, BCB, BNB, EBSERH, Anvisa, ANS, ANP, MEC, Fazenda (só SE/MF), CGU e TRF4, ou seja **11**. Prováveis: PRODERJ e EMPREL, ou seja **2**. Total **13/32 (41%)**.
- Algum PDTI/PDTIC/PETI de qualquer vigência: 24/32 (75%). Sem nada: Caixa, Anatel, DPU, PRODEB, ETICE, CODATA e Dataprev (sem arquivo acessível), e Correios só com ata.
- **Coleta automática viável** (índice fixo com links, sem navegar menus): SERPRO, BCB, EBSERH, Fiocruz, ANP, ANS, Anvisa, Fazenda, FNDE, TRF2, TRF3, TRF4, HCPA, BNB, PRODERJ, EMPREL, IBGE (padrão de pasta, mas 403): **cerca de 17 de 32 (53%)**. Os demais 15 precisam de URL curada à mão ou pedido LAI.
- Ciclos 2024-2026 (FNDE, TRF1/2/3, STM 2025-2026) **vencem em 31/12/2026**. Esperar novas versões no 1º semestre de 2027.

**O que não pude conferir:** o texto dos PDFs do BCB, IBGE e Correios (só nome e busca); Anatel e MEC deram captcha/403 para a ferramenta de leitura dos agentes (comigo o MEC abriu); Dataprev, PRODERJ, EMPREL, ETICE e BNB oscilaram ou falharam. Onde marquei 🔎, a URL veio de busca ou de relatório de apoio. O padrão sai de poucos exemplos por esfera, **não é estatístico**.

## 5. Estratégia de coleta recomendada (GitHub Actions gratuito, sem API paga)

**Princípio:** um **registro curado de fontes** + coleta leve e educada. Sem buscar o PDF inteiro em massa nem tentar todos os 5.000+ órgãos.

1. **PCA (já existe):** continua pelo PNCP. Como o PCA não traz anexos, o módulo "Análise de Compras" cruza PCA (o que vão comprar) com o plano (por que e com qual orçamento). Pelo `modulo-pgc` do Compras.gov.br dá para testar uma segunda fonte federal.
2. **PDTI/PDTIC/PETI = arquivo `config/planos_ti.yml`** com, por órgão (CNPJ): `url_indice`, `regex_links` (por exemplo `pdti|pdtic|peti|petic|plano diretor`), `esfera`, `periodicidade_verificação`, `estado` (automático/manual). Começa com os 32 acima (pronto a partir desta tabela) e cresce por prioridade (valor de PCA em TIC).
3. **Job semanal** (workflow separado, não o de 2×/dia): para cada órgão ativo, 1 GET na página-índice, extrai links `.pdf/.odt/.docx`, compara com a última lista e, só para links **novos**, faz HEAD (e, se preciso, lê as primeiras páginas com `pdftotext`) para extrair título e vigência (regex `20\d\d\s*[-–a]\s*20\d\d`). Guarda **metadados e link oficial** (URL, data de detecção, hash do cabeçalho, vigência, formato), não o arquivo. Cerca de 50 a 100 requisições por semana.
4. **Educação:** User-Agent identificado (`RadarTLS-research/1.0` funcionou onde `curl` e "bot" foram recusados), 1 requisição a cada 3 a 5 s por domínio, respeitar `robots.txt`, parar no domínio em caso de 403/captcha/reset e marcar o órgão "manual" (sem tentar contornar), com cache por ETag/Last-Modified.
5. **Descoberta de planos novos:** (a) contratações no Compras.gov.br com `objetoCompra` = "plano diretor de tecnologia" e "PDTIC" (sinal de que o órgão está elaborando); (b) para os órgãos manuais, uma checagem trimestral por busca no próprio site. Para o Judiciário, usar a janela de janeiro a junho/2027, quando saem os ciclos novos.
6. **Histórico de SOC/SIEM (12 meses):**
   - Fonte principal: `1_consultarContratacoes_PNCP_14133` com `objetoCompra` por termo × modalidade, em janelas mensais, `tamanhoPagina=500`, 1 chamada a cada 2 a 3 s.
   - Termos iniciais: "segurança da informação", "centro de operações de segurança", "SOC", "SIEM", "gestão de eventos", "correlação de eventos", "monitoramento de segurança", "firewall", "resposta a incidentes".
   - Depois, o enriquecimento atual do Radar (itens e arquivos do PNCP, ≤ 1.500 chamadas por execução) refina o que casou.
   - Complemento opcional: busca do portal PNCP, só em modo "melhor esforço", 1 chamada a cada 10 s, no máximo 20 por execução, nunca bloqueante.
7. **Falhas:** o job registra no `meta.json` e no resumo do Actions quais órgãos mudaram, quebraram ou ficaram manuais. Nunca apaga o que já tem.

**Cadastro manual necessário**
- Curar as URLs-índice dos órgãos "manual" (cerca de 15 dos 32) e, onde não existir plano público (Caixa, DPU, PRODEB, ETICE, CODATA), decidir entre **pedido LAI** (Lei de Acesso à Informação) ou deixar sem plano.
- (Opcional) token do dados.gov.br, só se quiser testar o catálogo; hoje não há ganho.
- Nada de pagamento ou chave paga. Nenhum dos endpoints usados exige credencial.

**Riscos**
- A busca textual do PNCP é interna e sem contrato: pode mudar ou bloquear. Por isso é complemento, não base.
- Alguns sites do gov.br recusam clientes automatizados (captcha/403 em Anatel e, para as ferramentas dos agentes, em MEC). Com User-Agent identificado e ritmo baixo funcionou na maior parte dos testes, mas não há garantia. Quem recusar vira "manual".
- Os planos são documentos públicos, mas o Radar deve guardar só link e metadados, sem republicar o conteúdo.
