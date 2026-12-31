# Radar TLS: estado e plano (atualizado em 28/12/2026)

O João pediu, em 23/12/2026, para terminar o filtro SOC e depois parar o Radar. As fases 2 a 4 só voltam se ele pedir. Nada foi descartado. Este documento diz onde o trabalho parou e como retomar.

## Estado

**Filtro SOC (PR #13, branch `feat/filtro-soc`): entregue na `main` em 24/12/2026.**
- Chip "SOC" com contador em Oportunidades e Atas, busca salva com SOC, selos no card e bloco "Por que é SOC" no detalhe.
- Detector em `collector/radar/soc.py`, usado na coleta de contratações, atas, contratos e PCA.
- A marca SOC fica dentro de `classificacao`: vai só ao Supabase, nunca à branch `data`. Registros só-SOC aparecem só com o chip ligado e ficam fora dos KPIs e do CRM automático.
- Nos 13.831 registros já coletados, 43 são SOC.
- Testes:
  - pytest: 247 passaram e 31 foram ignorados (com os dados reais: 248 e 30).
  - Web: 50 passaram; o build passou.
  - Playwright: 46 de 46.
  - CI do commit `1b5e9b3`: os 4 jobs passaram (collector-tests, web, source-probe, pipeline-e2e).
- Revisão: aprovado pelo Revisor, pelo Auditor de Segurança e pelo Auditor de Qualidade (nota 8,0). Nenhum item bloqueia; o que pediram foi corrigido nos commits `d35159b` e `c8b51e2`.
- A descrição do PR no GitHub é de antes das últimas rodadas. Os números acima são os atuais.
- Merge feito pelo João (23/12/2026), depois do CI verde e das auditorias aprovadas. A coleta automática (11:07 e 18:07 de Brasília) passa a usar o código novo.

**CRM automático mais enxuto e motivo do lixo (PR #14): na `main` em 28/12/2026.**
- O CRM automático só recebe edital publicado ou com propostas abertas (prazo ainda valendo, em hora de Brasília) e PCA (`crm_automatico.estagios`).
- Jogar no lixo pede o motivo (`crm.motivo_lixo`); o painel do lixo resume os motivos. As 40 automáticas de julgamento/contrato que ninguém tinha tocado foram para o lixo com o motivo da regra.
- O PR não passou pelo Revisor nem pelos auditores. Revisão posterior de qualidade e segurança: prazo comparado em UTC (corrigido para hora de Brasília), CSV do CRM sem proteção contra fórmula em texto livre (corrigido) e janela do motivo sem Esc/foco (corrigido). Correções em PR próprio.

**Análise de Compras: não começou.** O menu continua "Em breve". Há uma pesquisa de fontes e um rascunho de telas (abaixo).

## Plano para retomar

Pelo pedido original, o trabalho vai em fases, com PRs pequenos, CI verde e revisão do Revisor e dos dois auditores. Telas passam primeiro pelo Figma (Designer de Produto).

1. **PR 1, filtro SOC:** feito (PR #13).
2. **PR 2, base do módulo e visões:** menu Análise de Compras com as visões por vendedor, UF e conta; lista por órgão com PCA, PDTI, PDTIC/PTIC e PETI (Encontrado / Vencido / Não localizado), vigência e data da última coleta. Começa pelos órgãos de `config/orgaos_relevantes.yml` e pelos territórios dos vendedores. Foco: 2027.
3. **PR 3, coleta dos planos de TI:**
   - `config/planos_ti.yml` com a página-índice de cada órgão.
   - Um job semanal, separado do de 2 vezes por dia, que guarda o link oficial, a data de coleta e a vigência.
   - A cópia dos documentos fica no Storage privado do Supabase.
   - Detalhes e a amostra de 32 órgãos estão em [pesquisa-fontes-planos-ti.md](pesquisa-fontes-planos-ti.md).
4. **PR 4, análises:** análise geral por órgão e aderência ao portfólio TLS. A aderência é comercial: fica só no Supabase, atrás do login, nunca no repositório nem na branch `data`.

**Também para depois:**
- Recuperar os registros só-SOC antigos, que o pré-filtro antigo descartou, com uma carga pela API de dados abertos do Compras.gov.br. **Em andamento (PR 4):** comando `soc-historico` e workflow manual "Histórico de SOC". Gravar na base depende do ok do João.
- Rodar `python -m radar probe --pca` para confirmar as classes de PCA de serviços de segurança. **Feito no PR 4 (29/12/2026):** a amostra por `/v1/pca/atualizacao` falhou (HTTP 500 o dia todo), então o probe passou a ler também o CSV do PCA de cada órgão relevante. Nos 15 órgãos com PCA publicado, os itens de SOC caíram nas classes 162 (gerenciamento em TIC) e 173 (consultoria em TIC), que entraram em `fontes.yml`. O volume delas na coleta diária ainda não foi medido.

## Decisões que dependem do João

- Plano de coleta do PR 3. Sugestão: só os 32 órgãos da amostra, depois por prioridade.
- Pedido LAI para os órgãos sem plano público: Caixa, DPU, PRODEB, ETICE e CODATA.
- ~~Análise geral com IA paga ou por regras.~~ Decidido (28/12/2026): por regras, sem IA paga. Cada ponto da análise mostra o trecho e a página do documento; sem trecho, o ponto não aparece.
- Arquivo do Figma para o Designer de Produto: o PR 2 depende dele.
- Lista de termos SOC: continua pública no código. Os termos e textos são públicos; o que é privado é a classificação TLS.

## Regras que continuam valendo

- O repositório e a branch `data` são públicos e só têm dados públicos do PNCP.
- Ofertas, portfólio TLS, classificação, aderência e tudo o que é comercial ficam no Supabase, atrás do login.
- Testes e CI usam a base sintética.
- Credenciais ou acessos novos: pedir ao João.
