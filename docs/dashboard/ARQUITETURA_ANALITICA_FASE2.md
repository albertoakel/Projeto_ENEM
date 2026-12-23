# Arquitetura Analítica — Dashboard ENEM | Fase 2

> **Status:** documento de trabalho — versão 0.1  
> **Data:** 30/11/2026  
> **Ambiente de desenvolvimento:** `dash_render_v2/app_render`  
> **Branch:** `fase2-dashboard`  
> **Produção preservada em:** `Projeto_ENEM/app_render` — branch `master`

---

## 1. Finalidade deste documento

Este documento estabelece a referência analítica e funcional para a reestruturação do Dashboard ENEM na Fase 2.

A Fase 2 **não consiste em apenas reorganizar os gráficos existentes**. O objetivo é construir uma experiência mais clara de exploração dos dados, partindo das perguntas de pesquisa, dos resultados dos sete estudos analíticos e das necessidades de uso do Dashboard.

Os gráficos, layouts e callbacks da versão anterior serão utilizados como referências e fontes de código quando forem úteis, mas não são requisitos a preservar. Novas visualizações, indicadores, interações e formas de apresentação podem ser propostas. Componentes antigos podem ser combinados, reformulados ou retirados quando isso simplificar a comunicação sem comprometer a informação.

Este documento orienta as decisões da Fase 2. Ele **não é ainda uma especificação visual definitiva nem uma autorização para implementar todos os componentes aqui sugeridos**. As propostas marcadas como candidatas precisarão ser avaliadas e aprovadas antes da implementação.

## 2. Escopo e materiais de referência

### 2.1 Escopo analítico

A arquitetura considera os estudos **Q1 a Q7**:

| Eixo | Estudo                                           | Dimensão principal                                |
| ---- | ------------------------------------------------ | ------------------------------------------------- |
| Q1   | Evolução da participação no ENEM                 | Participação, presença e distribuição territorial |
| Q2   | Desigualdade de gênero                           | Composição por sexo e diferenças de desempenho    |
| Q3   | Desempenho por dependência administrativa        | Participação e diferenças entre redes escolares   |
| Q4   | Idade e trajetória dos participantes             | Composição etária e desempenho por idade          |
| Q5   | Desigualdade territorial e desempenho municipal  | Evolução e desigualdade entre municípios          |
| Q6   | Distribuição e desigualdade do desempenho        | Dispersão, quartis e diferenças entre grupos      |
| Q7   | Relações entre participação, perfil e desempenho | Associações entre dimensões analíticas            |

**Q8 está fora do escopo desta etapa**, conforme decisão do projeto. Não deve orientar a arquitetura atual nem ser incorporado ao Dashboard nesta fase.

### 2.2 Materiais examinados

- README dos estudos analíticos;
- notebooks Q1–Q7 enviados em `estudos_analiticos(1).zip`;
- módulo compartilhado `eda2.py` e inicialização `_setup2.py` presentes no mesmo pacote;
- pacote da aplicação de produção enviado em `app_render_producao_nova.zip`;
- estrutura e decisões registradas durante a Fase 1 de otimização.

A análise dos notebooks considerou objetivos, períodos, fontes, funções chamadas, seções de análise, comentários, resultados e visualizações registradas. O código da aplicação foi utilizado para levantar a estrutura atual de páginas, layouts, filtros e carregamento de dados.

### 2.3 Limites do escopo

- O estudo é concentrado no estado do Pará (PA), com referência territorial `ESC` nos notebooks Q1–Q7.
- A aplicação de produção já prevê as referências `ESC` e `PROVA`; a arquitetura deve manter essa capacidade, mas não presumir que todos os resultados dos estudos estejam disponíveis para as duas referências.
- O período de cada análise depende da disponibilidade e da comparabilidade das variáveis. Não existe um único intervalo histórico válido para todos os indicadores.
- Os resultados analíticos são predominantemente descritivos e agregados. Correlações entre municípios não devem ser interpretadas como relações individuais ou evidência causal.

## 3. Princípios orientadores

### 3.1 A pergunta analítica vem antes do gráfico

Cada visualização deve responder a uma pergunta concreta. A escolha do gráfico será feita depois de definir:

1. qual informação precisa ser comunicada;
2. qual comparação ou padrão deve ser percebido;
3. qual unidade de análise está sendo utilizada;
4. quais grupos, períodos e denominadores são necessários;
5. qual visualização comunica a informação com menor esforço cognitivo.

Não há obrigação de reproduzir gráficos dos notebooks ou do Dashboard anterior.

### 3.2 Simplificar a apresentação, não empobrecer a análise

A interface deve reduzir repetição visual, excesso de cartões e gráficos simultâneos. A simplificação não pode eliminar denominadores, tamanho amostral, cobertura, períodos de comparabilidade ou ressalvas metodológicas necessárias à interpretação.

### 3.3 Um lugar principal para cada resultado

Cada indicador ou resultado deve ter uma área principal no Dashboard. Outras páginas podem fazer referência ao mesmo conceito quando responderem a uma pergunta diferente, mas não devem repetir a mesma visualização sem justificativa analítica.

### 3.4 Síntese e aprofundamento

A experiência deve oferecer, em camadas:

- **Síntese:** poucos indicadores e mensagens principais;
- **Exploração:** visualizações interativas, filtros e comparações;
- **Contexto metodológico:** períodos, cobertura, tamanho amostral, definição do indicador e limitações.

A organização final poderá utilizar seções, abas, seletores ou aprofundamentos sob demanda. A escolha do componente de interface ainda não está fechada.

### 3.5 Contexto sempre visível

Quando aplicável, a visualização deve deixar claro:

- ano ou intervalo de anos;
- disciplina;
- grupo ou dependência administrativa;
- referência territorial (`ESC` ou `PROVA`);
- unidade e escala da medida;
- número de municípios ou observações válidas;
- critério mínimo de elegibilidade;
- período de comparabilidade.

### 3.6 Desempenho como requisito desde o desenho

A arquitetura visual e a arquitetura de dados devem ser planejadas juntas. Uma visualização não deve provocar carregamento de tabelas ou cálculos que não utiliza. A página deve ser construída sob demanda, e o processamento deve ocorrer somente quando os filtros e a análise selecionada exigirem.

## 4. Nova arquitetura de páginas

A organização de referência passa a ter três páginas. Os títulos abaixo foram acordados durante a discussão da Fase 2.

---

## 4.1 Página 01 — Participação e acesso ao ENEM

### Pergunta central

**Como evoluiu a participação no ENEM no Pará e como ela se distribui entre municípios e segmentos escolares?**

### Eixos de referência

- **Principal:** Q1 — Evolução da participação;
- **Complementar:** Q3 — participação por dependência administrativa;
- **Relações de apoio:** Q7, quando a expansão da participação precisar ser relacionada a resultados de desempenho. A análise correlacional completa deve ter sua apresentação principal na Página 03.

### Dimensões que podem compor a página

| Módulo candidato               | Conteúdo                                                                                         | Base principal      | Observações                                                                                             |
| ------------------------------ | ------------------------------------------------------------------------------------------------ | ------------------- | ------------------------------------------------------------------------------------------------------- |
| 1.1 Evolução da participação   | Número anual de participantes registrados e mudanças entre anos                                  | `painel`            | Distinguir contagem anual de total acumulado; evitar interpretar variações extraordinárias sem contexto |
| 1.2 Presença na aplicação      | Presentes, ausentes e taxa de presença, conforme disponibilidade da fonte                        | `painel` e/ou `dsp` | Definir precisamente numerador e denominador antes de escolher o indicador                              |
| 1.3 Distribuição municipal     | Participação absoluta e participação relativa dos municípios                                     | `painel`            | A participação municipal deve ser calculada em relação ao total estadual do mesmo ano                   |
| 1.4 Concentração territorial   | HHI, Gini e participação acumulada dos maiores municípios                                        | `painel`            | Não confundir concentração da participação com desigualdade de desempenho                               |
| 1.5 Composição por dependência | Participação das redes pública e privada e, quando viável, das quatro categorias administrativas | `painel`            | Mostrar a categoria não informada separadamente; não redistribuí-la entre as redes                      |

### Possíveis formas de apresentação

As opções abaixo são hipóteses para prototipagem, não decisões de gráfico:

- série temporal principal, com possibilidade de alternar entre quantidade, variação anual e participação relativa;
- indicador de presença com seu denominador explícito;
- visão territorial de participação combinando mapa, ranking ou distribuição, sem exibir todos os elementos simultaneamente;
- evolução da concentração territorial em uma única visualização, com seleção do indicador (HHI, Gini ou participação acumulada dos maiores municípios);
- composição da participação por dependência em visualização temporal compacta.

### Resultados dos estudos que ajudam a orientar a narrativa

- Entre 2003 e 2025, 127 dos 140 municípios comparáveis apresentaram crescimento no número de participantes (90,7%).
- O HHI municipal caiu de 0,1389 em 2001 para 0,0495 em 2025.
- Belém concentrou 18,5% dos participantes em 2025.
- Em 2024, o número de participantes aumentou 104,1% em relação a 2023.
- Em 2025, aproximadamente 78,7% dos inscritos foram registrados como presentes.

Esses resultados podem orientar destaques contextuais, mas não precisam ser transformados automaticamente em cartões permanentes.

### Cuidados de interpretação

1. A participação registrada nas bases não é, por si só, medida da população jovem, da demanda potencial ou do acesso educacional de toda a população.
2. A cobertura municipal é muito reduzida nos primeiros anos: cinco municípios em 1998, 60 em 1999 e 78 em 2000; passa a ser mais ampla a partir de 2001 e alcança 140 municípios em 2003. Comparações de longo prazo devem mostrar essa limitação.
3. O aumento de 104,1% em 2024 deve ser contextualizado. O próprio estudo recomenda considerar mudanças de cobertura, registro ou composição dos dados antes de atribuir a variação exclusivamente à procura pelo exame.
4. O total de participantes deve ser descrito como registros/participantes contabilizados na base, sem afirmar que corresponde a pessoas únicas ao longo de vários anos.
5. Presença e inscrição são conceitos distintos. A taxa de presença precisa identificar claramente o total de inscritos usado como denominador e a disponibilidade desse campo em cada ano.
6. A participação por dependência administrativa considera somente registros classificados quando essa for a metodologia do indicador. A categoria não informada deve continuar explícita.







---

## 4.2 Página 02 — Perfil dos participantes e redes escolares

### Pergunta central

**Quem participa do ENEM e como a composição por sexo, idade e dependência administrativa se relaciona às diferenças de desempenho?**

### Eixos de referência

- **Q2:** desigualdade de gênero;
- **Q3:** dependência administrativa, principalmente desempenho por rede;
- **Q4:** idade e trajetória;
- **Complementos do Q6:** amplitudes e dispersão entre grupos;
- **Relação do Q7 com apresentação principal nesta página:** R03 — composição por sexo e desempenho municipal. A leitura deve ser identificada como associação agregada entre municípios, não como desempenho individual por sexo.

### Dimensões que podem compor a página

| Módulo candidato                | Conteúdo                                                                        | Base principal           | Observações                                                              |
| ------------------------------- | ------------------------------------------------------------------------------- | ------------------------ | ------------------------------------------------------------------------ |
| 2.1 Composição por sexo         | Quantidade e proporção de participantes por sexo ao longo do tempo              | `painel`                 | Destacar a mudança de composição, não apenas as contagens                |
| 2.2 Perfil etário               | Distribuição das cinco faixas etárias e participação dos grupos mais jovens     | `faixa`                  | Exibir cobertura e categorias utilizadas                                 |
| 2.3 Desempenho por sexo         | Médias e diferenças entre grupos por disciplina                                 | `dsp`                    | Mostrar o sinal do gap e o número de notas válidas                       |
| 2.4 Desempenho por faixa etária | Médias por idade, comparação entre faixas e amplitudes                          | `dsp`                    | Evitar reduzir a análise apenas aos extremos etários                     |
| 2.5 Redes escolares             | Participação e desempenho nas categorias federal, estadual, municipal e privada | `painel` e `grupo`       | Separar participação por rede de comparação de desempenho                |
| 2.6 Diferenças entre grupos     | Amplitudes, intervalos e medidas de dispersão entre sexo, idade e dependência   | `dsp`, `faixa` e `grupo` | Apresentar somente medidas com unidade, cobertura e interpretação claras |

### Possíveis formas de apresentação

- composição percentual ao longo do tempo para sexo e idade;
- comparação de grupos em uma visualização comum, com disciplina selecionável;
- gráfico de diferenças (gap) entre grupos, acompanhado de médias ou valores de referência;
- comparação entre as quatro dependências administrativas, com opção de agrupá-las em rede pública e privada quando a pergunta exigir;
- distribuição etária associada ao desempenho, com `n_validos` visível;
- intervalos de confiança somente quando a metodologia e o tamanho amostral os sustentarem.

A interface deverá evitar mostrar simultaneamente todas as combinações de sexo, faixa etária, dependência e disciplina. A exploração deve ser guiada por seleção de dimensão e disciplina.

### Resultados dos estudos que ajudam a orientar a narrativa

**Sexo (Q2)**

- As mulheres foram maioria nos anos com informação disponível entre 1998 e 2023.
- A proporção feminina passou de 63,6% em 2001 para 55,5% em 2023.
- Em 2023, as médias masculinas foram superiores em CH, CN e MT; as médias femininas foram superiores em Redação; em LC a diferença foi pequena.

**Dependência administrativa (Q3)**

- A participação privada chegou a 24,7% em 2021 e recuou para 10,8% em 2025.
- Em 2025, a rede pública representou 89,2% dos participantes classificados.
- Entre 2009 e 2025, as diferenças público–privado diminuíram em CH, CN e LC, mas aumentaram em MT e Redação.
- As quatro categorias administrativas não devem ser reduzidas automaticamente à comparação pública–privada: a rede federal, estadual e municipal pode apresentar padrões distintos.

**Idade (Q4)**

- A participação de 17–20 anos passou de 54,6% em 2001 para 92,2% em 2023.
- A participação de pessoas com até 20 anos passou de 56,1% para 93,6%.
- Em 2023, a diferença entre participantes com menos de 17 anos e aqueles acima de 40 anos chegou a aproximadamente 402,2 pontos em Redação e 176,7 pontos em Matemática.
- A cobertura territorial foi desigual: 141 municípios tinham registros para 17–20 anos, contra 34 municípios para participantes acima de 40 anos.

### Cuidados de interpretação

1. As séries de sexo e idade não chegam a 2025 nas fontes detalhadas examinadas; não estender automaticamente esses indicadores para anos sem dados.
2. Em Q2, a comparação municipal de desempenho em 2023 exige pelo menos 200 notas válidas em cada grupo (feminino e masculino), resultando em apenas dez municípios elegíveis por disciplina. Esse filtro não deve ser ocultado.
3. Em Q3, a comparação territorial entre redes utilizou critério de mais de 100 notas válidas em cada setor. Em 2025, apenas 61 de 710 combinações município-disciplina atenderam ao critério informado no README dos estudos.
4. Diferenças entre médias de grupos não demonstram que sexo ou idade causem diferenças de desempenho.
5. O número de participantes e o número de notas válidas não são intercambiáveis. Cada gráfico de desempenho precisa indicar o denominador efetivo.
6. A comparação entre as quatro dependências administrativas deve respeitar a cobertura de cada categoria. A ausência de observações ou a baixa cobertura não deve ser apresentada como desempenho zero.
7. A diferença público–privado e a associação entre participação pública e média municipal são perguntas distintas. A segunda não deve ser apresentada como se fosse uma comparação direta entre notas de estudantes das duas redes.

---

## 4.3 Página 03 — Desempenho e desigualdades territoriais

### Pergunta central

**Como o desempenho evolui, como as notas se distribuem e onde estão as desigualdades entre municípios e grupos?**

### Eixos de referência

- **Q5:** desigualdade territorial e desempenho municipal;
- **Q6:** distribuição e desigualdade do desempenho;
- **Q7:** relações entre participação, perfil e desempenho;
- **Integração de funcionalidades atuais:** Mapas municipais e Análise municipal.

### Dimensões que podem compor a página

| Módulo candidato                  | Conteúdo                                                    | Base principal                                   | Observações                                                                            |
| --------------------------------- | ----------------------------------------------------------- | ------------------------------------------------ | -------------------------------------------------------------------------------------- |
| 3.1 Evolução do desempenho        | Médias estaduais e municipais por disciplina                | `painel` e `dsp`                                 | Médias devem indicar ponderação e notas válidas                                        |
| 3.2 Distribuição territorial      | Mapa temático e ranking de municípios                       | `painel` e/ou `dsp`                              | Unificar com filtros e critérios da análise municipal                                  |
| 3.3 Comparação municipal          | Evolução e comparação de municípios selecionados            | `painel` e `dsp`                                 | Evitar excesso de séries simultâneas; município e disciplina devem estar claros        |
| 3.4 Desigualdade entre municípios | Quartis das médias municipais, IQR, CV, Gini e estabilidade | `dsp` e/ou `painel`                              | Identificar sempre que os quartis representam médias municipais, não notas individuais |
| 3.5 Distribuição do desempenho    | Amplitudes e dispersão entre municípios e grupos            | `painel`, `grupo`, `faixa` e `dsp`               | Separar dispersão dentro do município de dispersão entre municípios                    |
| 3.6 Relações entre dimensões      | Associações do Q7                                           | `painel`, `faixa`, `grupo` e desempenho derivado | Apresentar coeficiente, N, período e interpretação agregada                            |

### Possíveis formas de apresentação

- evolução temporal por disciplina, respeitando a separação dos períodos do ENEM;
- mapa de desempenho com seleção de ano e disciplina, acompanhado de ranking ou distribuição complementar;
- seleção de um município principal e comparação com poucos municípios adicionais;
- visualização de distribuição das médias municipais (por exemplo, quartis/IQR ou faixa central), com o número de municípios elegíveis;
- indicadores de estabilidade e evolução municipal, evitando rankings isolados sem contexto temporal;
- área de relações entre variáveis com dispersões ou resumos de correlação, sem transformar todas as cinco investigações do Q7 em cinco gráficos permanentes.

### Resultados dos estudos que ajudam a orientar a narrativa

**Desigualdade territorial (Q5)**

- O coeficiente de variação municipal de Matemática passou de 2,50% em 2009 para 5,84% em 2023.
- Belém e Castanhal estiveram no Top 10 em todos os anos de 2009 a 2023 nas quatro disciplinas objetivas consideradas.
- A correlação mediana entre logaritmo do número de participantes e média municipal variou, conforme a disciplina, de 0,583 em Redação a 0,645 em Ciências Humanas.
- A evolução estadual das médias não foi acompanhada por todos os municípios.

**Distribuição do desempenho (Q6)**

- Em Matemática, o desvio-padrão combinado aproximado passou de 77,6 pontos em 2009 para 105,5 em 2025.
- O IQR mediano municipal de Matemática passou de 81,4 para 110,0 pontos no mesmo período.
- Em 2023, a amplitude mediana municipal entre faixas etárias chegou a 284,6 pontos em Redação e 112,8 em Matemática.
- As notas zero representaram aproximadamente 5,7% dos registros de Redação em 2023, enquanto nas provas objetivas permaneceram abaixo de 0,6%.

**Relações entre dimensões (Q7)**

- A expansão da participação não apresentou associação positiva generalizada com a mudança das médias municipais; Matemática apresentou associação de Spearman de −0,332 no recorte 2009–2025.
- A proporção de participantes da rede pública apresentou associação negativa com as médias municipais nas cinco disciplinas no período 2009–2025.
- A composição por sexo apresentou associações geralmente fracas e variáveis.
- A relação entre diversidade etária e dispersão variou por disciplina e indicador; o padrão entre grupos de municípios foi mais definido nas quatro provas objetivas do que em Redação.
- O gap público–privado foi mais negativo nos grupos de municípios com médias mais elevadas, especialmente em Matemática e Redação.

### Cuidados de interpretação

1. Os quartis apresentados em Q6 resumem a distribuição das **médias municipais**. Não são quartis das notas individuais de todos os participantes do estado.
2. O desvio-padrão combinado aproximado e o IQR municipal representam aspectos diferentes da dispersão. A legenda precisa nomear a unidade de análise.
3. A relação entre número de participantes e média municipal não demonstra causalidade. Também não permite inferir uma relação individual entre participação e nota.
4. A correlação entre proporção da rede pública e média municipal não é uma comparação de desempenho individual entre estudantes públicos e privados. A média municipal reúne o conjunto de participantes.
5. Os cálculos de correlação do Q7 exigem pares completos e, na função compartilhada examinada, um mínimo de oito municípios por grupo de análise. O N efetivo deve ser mostrado.
6. O gap público–privado só pode ser calculado nos municípios com informações válidas para as duas redes. A cobertura reduzida deve ser apresentada ao usuário.
7. Mapas e rankings devem indicar critérios de elegibilidade e evitar classificar como pior desempenho os municípios sem cobertura suficiente.

---

## 5. Papel transversal do Q7

O Q7 não será tratado como uma página autônoma. Suas cinco relações serão encaminhadas para a área em que ajudam a responder uma pergunta principal.

| Relação do Q7 | Pergunta                                            | Localização principal proposta     | Cuidado central                                                                    |
| ------------- | --------------------------------------------------- | ---------------------------------- | ---------------------------------------------------------------------------------- |
| R01           | Crescimento da participação × mudança do desempenho | Página 03                          | Relação entre variações municipais; não é causalidade                              |
| R02           | Participação da rede pública × desempenho municipal | Página 03                          | A média municipal reúne todas as dependências                                      |
| R03           | Composição por sexo × desempenho municipal          | Página 02                          | Relação agregada municipal, não diferença individual entre sexos                   |
| R04           | Diversidade etária × dispersão do desempenho        | Página 02 ou 03 — decisão pendente | Definir se a apresentação será orientada ao perfil ou à desigualdade das notas     |
| R05           | Gap entre redes × desigualdade territorial          | Página 03                          | Cobertura depende de resultados nas duas redes; relação varia por disciplina e ano |

A posição final de R04 permanece aberta, pois pode fazer sentido tanto na exploração do perfil etário quanto na análise da dispersão do desempenho. A escolha deverá considerar o fluxo de leitura e evitar duplicação.

## 6. Matriz de fontes e carregamento por módulo

Os notebooks não usam todos os produtos de consumo em todos os eixos. Esse fato deve orientar o desenho do carregador da Fase 2.

### 6.1 Fontes

| Produto  | Uso analítico observado nos estudos                                                  |
| -------- | ------------------------------------------------------------------------------------ |
| `painel` | Participação, estatísticas municipais, médias agregadas e dependência administrativa |
| `faixa`  | Participação e composição por faixa etária                                           |
| `grupo`  | Desempenho por grupos e dependência administrativa                                   |
| `dsp`    | Detalhamento de desempenho, sexo, faixa etária e dispersão                           |
| `shape`  | Geometrias municipais para mapas                                                     |

### 6.2 Dependências observadas nos notebooks

| Eixo | Fontes efetivamente carregadas no notebook |
| ---- | ------------------------------------------ |
| Q1   | `painel`, `dsp`                            |
| Q2   | `painel`, `dsp`                            |
| Q3   | `painel`, `grupo`                          |
| Q4   | `faixa`, `dsp`                             |
| Q5   | `painel`, `dsp`                            |
| Q6   | `painel`, `faixa`, `grupo`, `dsp`          |
| Q7   | `painel`, `faixa`, `grupo`                 |

Essa tabela registra as fontes carregadas pelos notebooks; ela não significa que cada visualização deva carregar todas elas. A Fase 2 deverá detalhar a dependência no nível de **módulo ou cálculo**, não somente no nível da página.

### 6.3 Diretriz de carregamento seletivo

A implementação atual do loader chama `read_allfiles2()` e, em seguida, lê as quatro bases (`painel`, `faixa`, `grupo` e `dsp`) em conjunto para a UF/referência solicitada. Isso é adequado como base funcional da Fase 1, mas não é o comportamento final desejado para a Fase 2.

**Diretriz proposta:** carregar somente as tabelas e colunas requeridas pelo módulo analítico acionado.

Exemplo conceitual:

- abrir a Página 01 e solicitar evolução de participação: carregar a fonte necessária para esse cálculo, sem ler automaticamente as quatro bases;
- abrir um módulo de idade na Página 02: carregar `faixa` e as colunas de `dsp` necessárias à análise selecionada;
- abrir o módulo territorial da Página 03: carregar as fontes necessárias ao mapa ou à comparação municipal selecionada;
- carregar fontes adicionais somente quando o usuário solicitar uma análise complementar que dependa delas.

A interface deve evitar executar análises de módulos não visitados. Quando diferentes módulos compartilham uma base ou um resultado intermediário, o cache poderá reutilizá-lo desde que tenha limite explícito e não mantenha cópias redundantes.

## 7. Regras metodológicas comuns

### 7.1 Referência territorial

Os estudos Q1–Q7 utilizam `ESC`, isto é, o município da escola como referência territorial. Não confundir município da escola com município de residência do participante.

A aplicação também oferece `PROVA`. Quando essa referência for selecionada, a interface deve atualizar rótulos, mapas e interpretações para deixar claro que a unidade territorial é o local de prova. Resultados dos notebooks em `ESC` não devem ser apresentados como se fossem resultados de `PROVA`.

### 7.2 Médias e denominadores

- Médias agregadas devem respeitar a ponderação pelo número de notas válidas, conforme a rotina analítica correspondente.
- Exibir `n_validos` ou o número de municípios utilizados quando a comparação depender desses valores.
- Não tratar número de participantes, número de inscrições, número de presentes e número de notas válidas como equivalentes.
- Ao comparar grupos, informar se a média é simples, ponderada ou uma mediana de médias municipais.

### 7.3 Comparabilidade histórica do ENEM

Os estudos distinguem dois grandes períodos:

- **1998–2008:** estrutura anterior ao Novo ENEM;
- **2009–2025:** estrutura com quatro áreas do conhecimento e Redação.

As escalas, estrutura das provas e disponibilidade das variáveis mudam ao longo do tempo. As séries não devem ser conectadas ou comparadas diretamente sem explicitar a transformação e a justificativa metodológica. O intervalo histórico válido deverá ser indicado por indicador e visualização.

### 7.4 Cobertura e elegibilidade

Os critérios mínimos variam conforme a pergunta. Exemplos observados:

- Q2: pelo menos 200 notas válidas em cada grupo de sexo para a comparação municipal de 2023;
- Q3: mais de 100 notas válidas em cada setor para determinadas comparações entre redes;
- Q5: o estudo utiliza critérios de elegibilidade e estabilidade próprios, incluindo N mínimo superior a 100 em parte das análises;
- Q7: correlações calculadas com pares completos e mínimo de oito municípios na função compartilhada examinada.

Não criar um único limite global para todo o Dashboard. O critério precisa ser associado à análise específica, aparecer na explicação ou tooltip e ser acompanhado do N efetivo.

### 7.5 Correlação e causalidade

As correlações de Pearson e Spearman são calculadas sobre dados agregados por município. Elas descrevem associação entre unidades territoriais; não demonstram causalidade e não podem ser transpostas para o comportamento individual dos estudantes.

### 7.6 Desigualdade e dispersão

Os nomes dos indicadores devem identificar a unidade de análise. Em particular:

- Gini da participação: concentração da participação entre municípios;
- Gini ou CV do desempenho: desigualdade/dispersão das médias municipais, conforme a rotina;
- IQR das médias municipais: dispersão da distribuição das médias dos municípios;
- IQR interno das notas: dispersão dentro de um grupo ou município, conforme a fonte.

Não usar o mesmo rótulo genérico “desigualdade” para medidas diferentes sem explicar sua construção.

## 8. Requisitos técnicos herdados da Fase 1

A Fase 2 deve aproveitar os testes e rotinas já validados, sem pressupor que toda otimização anterior resolva automaticamente os novos padrões de acesso aos dados.

### 8.1 Configuração de leitura e armazenamento

Manter como configuração de referência, sujeita à validação após as mudanças:

- PyArrow Memory Pool `system`, configurado antes da importação do PyArrow;
- `use_threads=False`;
- `read_dictionary=True` para colunas textuais compatíveis;
- separação física dos dados `ESC` e `PROVA`;
- Row Groups de 100.000 linhas;
- compressão Snappy e dictionary encoding;
- projeção de colunas durante a leitura;
- downcasting numérico em tempo de execução, não durante a gravação dos arquivos otimizados.

Os arquivos originais devem continuar preservados. A preparação de cada UF deve permanecer reproduzível por `preparar_consumo_dashboard.py`, com manifesto e validação dos oito arquivos derivados.

### 8.2 Cache e ciclo de vida dos dados

- Manter limite explícito de entradas para o cache de dados.
- Não manter simultaneamente DataFrames completos e cópias equivalentes sem necessidade.
- Reaproveitar resultados intermediários apenas quando houver benefício demonstrável.
- Invalidar caches quando UF ou referência mudar.
- Evitar cache de layouts e figuras em quantidade que provoque retenção excessiva.
- Manter cópias de trabalho superficiais ou mecanismos de Copy-on-Write quando forem compatíveis com as operações realizadas.

### 8.3 Layout, callbacks e cálculos

- Construir a página solicitada, não todas as páginas antecipadamente.
- Evitar recomputar agregações quando os filtros não mudaram.
- Separar cálculo analítico de montagem visual.
- Calcular somente a disciplina, ano, município e grupo selecionados quando possível.
- Não executar regressões ou correlações de forma antecipada se o usuário não abriu o módulo correspondente.
- Preservar a abordagem OLS leve com NumPy/SciPy onde ela atender à finalidade; não reintroduzir `statsmodels` sem justificativa e medição.
- Manter instrumentação de tempo, RSS e USS por etapa e callback.

### 8.4 Mapas

- Carregar geometria municipal somente para a página ou módulo que utiliza mapa.
- Manter cache geográfico limitado e por UF.
- Evitar reconstruir GeoJSON sem necessidade.
- Filtrar e agregar os dados antes de montar a figura geográfica.
- Não carregar shapefiles de todas as UFs quando apenas uma estiver selecionada.

### 8.5 Medição desde o início

Cada implementação deverá ser acompanhada por medições comparáveis:

- memória do processo antes e depois do carregamento;
- RSS e USS após cada etapa relevante;
- tempo de leitura de cada Parquet;
- tempo de preparação dos dados;
- tempo de criação da figura/layout;
- memória após callbacks e troca de página;
- quantidade de entradas e tamanho dos caches.

Os testes devem distinguir primeiro carregamento, cache hit, alternância `ESC`/`PROVA` e navegação repetida. Medições locais e métricas do Render devem ser registradas separadamente.

## 9. Inventário da aplicação anterior — referência, não obrigação

O pacote da aplicação de produção usado como referência contém quatro páginas:

1. Visão Geral;
2. Mapas municipais;
3. Análise municipal;
4. Perfil dos participantes.

No inventário do código examinado, foram identificados 27 componentes `dcc.Graph` distribuídos da seguinte forma:

| Página anterior          | Componentes `dcc.Graph` identificados |
| ------------------------ | -------------------------------------:|
| Visão Geral              | 13                                    |
| Mapas municipais         | 4                                     |
| Análise municipal        | 4                                     |
| Perfil dos participantes | 6                                     |
| **Total**                | **27**                                |

A contagem é um retrato da implementação analisada, não uma meta da Fase 2. Ela não significa 27 tipos distintos de gráfico nem 27 visualizações que precisem ser preservadas.

### 9.1 Principais oportunidades de reorganização

- Fundir a investigação territorial dos Mapas municipais e da Análise municipal dentro da Página 03, mas preservar as perguntas distintas de distribuição geográfica, evolução e comparação.
- Reduzir a repetição entre comparações público–privado e entre categorias administrativas, privilegiando um contexto de comparação selecionável.
- Reavaliar gráficos de distribuição por sexo e faixa etária que apresentem a mesma composição em perspectivas muito próximas.
- Incorporar, se confirmada a utilidade, a função de desempenho por faixa etária que aparece implementada no código, mas não está conectada ao layout/callback da versão examinada.
- Reavaliar os indicadores acumulados da Visão Geral: um total do período não deve ser interpretado como número de pessoas únicas.
- Substituir múltiplos gráficos simultâneos por uma visualização principal e controles de exploração quando a comparação for a mesma e apenas a dimensão variar.

## 10. Decisões tomadas e pontos em aberto

### 10.1 Decisões já tomadas

- A Fase 2 terá três páginas, com os títulos:
  1. Participação e acesso ao ENEM;
  2. Perfil dos participantes e redes escolares;
  3. Desempenho e desigualdades territoriais.
- A organização será guiada pelas perguntas de pesquisa e pela simplificação da informação.
- Os gráficos existentes são referências, não uma lista obrigatória.
- Os eixos Q1–Q7 fundamentam esta etapa.
- O eixo Q8 fica excluído por enquanto.
- A implementação será desenvolvida em `dash_render_v2/app_render`, na branch `fase2-dashboard`.
- A produção em `Projeto_ENEM/app_render`, na branch `master`, deve permanecer estável durante o desenvolvimento.
- A Fase 1 de otimização será reaproveitada como base técnica.

### 10.2 Decisões ainda abertas

- organização interna de cada página: seções, abas, seletores ou combinação desses recursos;
- indicadores de síntese que aparecerão no topo de cada página;
- gráficos finais e suas configurações;
- filtros globais e filtros específicos;
- tratamento de R04, entre Página 02 e Página 03;
- quais indicadores serão apresentados como mapa e quais como gráficos/tabelas;
- critérios de elegibilidade que devem aparecer por análise;
- estratégia final de carregamento granular e cache;
- valores-alvo de desempenho e memória para execução local e Render.

## 11. Plano de execução da Fase 2

| Etapa | Atividade                     | Produto esperado                   | Critério de conclusão                                                                   |
| ----- | ----------------------------- | ---------------------------------- | --------------------------------------------------------------------------------------- |
| 1     | Aprovar arquitetura analítica | Este documento revisado            | Páginas e módulos aprovados                                                             |
| 2     | Mapear os componentes atuais  | Matriz “atual → nova página”       | Cada gráfico/indicador classificado como manter, reformular, mover, combinar ou retirar |
| 3     | Definir experiência visual    | Wireframes ou protótipos estáticos | Hierarquia e navegação aprovadas                                                        |
| 4     | Definir dependências de dados | Matriz módulo × tabela × colunas   | Carregamento necessário especificado por módulo                                         |
| 5     | Implementar Página 01         | Primeira página funcional          | Cálculos conferidos e medição de memória concluída                                      |
| 6     | Implementar Página 02         | Segunda página funcional           | Cálculos conferidos e medição de memória concluída                                      |
| 7     | Implementar Página 03         | Terceira página funcional          | Cálculos conferidos e medição de memória concluída                                      |
| 8     | Validar conjunto              | Relatório de validação             | Resultados comparados aos estudos Q1–Q7; sem regressões funcionais relevantes           |
| 9     | Preparar publicação           | Versão candidata                   | Testes locais e Render concluídos antes de qualquer integração à `master`               |

### 11.1 Critérios de aceite por módulo

Um módulo estará pronto quando:

- responder a uma pergunta analítica definida;
- possuir indicador e unidade documentados;
- usar fonte e colunas identificadas;
- respeitar período e cobertura da fonte;
- exibir denominador/N e critério de elegibilidade quando aplicável;
- não duplicar informação sem justificativa;
- produzir resultados consistentes com os notebooks ou documentar diferenças metodológicas;
- carregar somente os dados necessários;
- possuir medição de tempo e memória;
- funcionar ao alternar ano, disciplina, UF ou referência quando esses filtros forem aplicáveis.

## 12. Próxima atividade imediata

A próxima entrega deve ser uma **matriz de correspondência entre os componentes da aplicação atual e os módulos desta arquitetura**.

Cada elemento da aplicação anterior será classificado como:

- **Manter:** continua respondendo a uma pergunta relevante e já está adequadamente apresentado;
- **Reformular:** a informação é relevante, mas a visualização ou a interação deve mudar;
- **Mover:** passa a integrar outra página;
- **Combinar:** compartilha contexto ou pergunta com outro elemento e deve ser apresentado em conjunto;
- **Retirar:** é redundante, pouco informativo ou não contribui o suficiente para a nova experiência;
- **Investigar:** depende de validação metodológica ou de decisão de produto.

Nenhum gráfico deve ser retirado apenas por aparecer em mais de um eixo. A classificação dependerá da pergunta, da unidade de análise e da informação efetivamente comunicada.

---

## Histórico de versões

| Versão | Data       | Alteração                                                                                                                                               |
| ------ | ---------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 0.1    | 30/11/2026 | Primeira organização da arquitetura de três páginas, baseada no README e nos notebooks Q1–Q7, no inventário da aplicação atual e nas decisões da Fase 2 |
