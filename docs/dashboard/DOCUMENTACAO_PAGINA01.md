# Página 01 — Participação e acesso ao ENEM

Esta documentação descreve a versão integrada e validada da Página 01 no diretório `app_render/`. A página está organizada em três módulos e utiliza a estrutura modular `pagina1_*.py`, com estilos divididos entre a base compartilhada e o CSS específico da página.

1. **Módulo 1 — Participação e presença:** evolução anual da participação e da presença na aplicação.
2. **Módulo 2 — Distribuição territorial:** mapa, ranking municipal e concentração territorial.
3. **Módulo 3 — Participação por dependência administrativa:** composição das redes pública/privada ou das quatro categorias administrativas.

A prévia local é iniciada por `prototipo_pagina01_completa.py`, na porta 8053. O ponto de entrada configura os filtros globais e registra os callbacks; os módulos visuais e a composição estão separados em `pages/`.

## 1. Arquivos de entrada e composição

| Arquivo                          | Responsabilidade                                                                                                                                                                                             |
| -------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `prototipo_pagina01_completa.py` | Ponto de entrada da prévia Dash. Define as UFs disponíveis e os valores-padrão, cria os filtros globais de UF, referência territorial e ano, monta o container da página e chama `registrar_callbacks(app)`. |
| `pages/pagina1_callbacks.py`     | Registra os callbacks da Página 1. Faz a carga inicial das bases, monta a página e atualiza KPIs, mapa, ranking, concentração e gráfico por dependência em resposta aos controles.                           |
| `pages/pagina1_layout.py`        | Compositor principal. Recebe as bases carregadas e monta, na ordem, os Módulos 1, 2 e 3.                                                                                                                     |
| `pages/pagina1_componentes.py`   | Componentes visuais e funções de formatação compartilhados pelos módulos da Página 1: cartões KPI, contagens, percentuais e variações percentuais.                                                           |
| `pages/pagina1_modulo1.py`       | Apresentação e cálculos visuais do Módulo 1: evolução da participação, evolução da presença, KPIs dinâmicos e série anual derivada da base municipal.                                                        |
| `pages/pagina1_modulo2.py`       | Apresentação do Módulo 2: mapa coroplético, ranking municipal, indicadores territoriais e concentração (HHI, Gini, Top 5 e Top 10).                                                                          |
| `pages/pagina1_modulo3.py`       | Apresentação do Módulo 3: gráfico de áreas empilhadas por rede pública/privada ou pelas quatro dependências administrativas.                                                                                 |

### Separação de responsabilidades

- `prototipo_pagina01_completa.py` configura e inicia a aplicação de prévia.
- `pagina1_callbacks.py` trata as interações e solicita os dados necessários.
- `pagina1_layout.py` organiza os módulos na página.
- `pagina1_modulo1.py`, `pagina1_modulo2.py` e `pagina1_modulo3.py` concentram a apresentação e as funções específicas de cada módulo.
- `pagina1_componentes.py` evita repetição de cartões e formatações.

Os antigos módulos com nomes `pagina01_*.py` pertencem à organização anterior. O fluxo atualizado utiliza os arquivos `pagina1_*.py` descritos nesta documentação. Antes de apagar qualquer arquivo legado ainda existente no repositório, é necessário confirmar que não há imports externos ou referências em outras aplicações.

## 2. Arquivos de dados e cálculos (`dash_utils/`)

| Arquivo                             | Responsabilidade na Página 01                                                                                                                                                                                                      |
| ----------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `dash_utils/territorio.py`          | Carrega e agrega a base municipal de participação; prepara a malha municipal e o GeoJSON; calcula indicadores territoriais e os dados usados no mapa, ranking e concentração. Utiliza cache para evitar releituras desnecessárias. |
| `dash_utils/participacao.py`        | Reúne funções de normalização, tratamento de referências `ESC`/`PROVA` e cálculo de indicadores e séries anuais de participação. É utilizado pelo Módulo 1 e pelos utilitários territoriais.                                       |
| `dash_utils/participacao_acesso.py` | Carrega, com projeção de colunas, os dados anuais necessários à presença e à dependência administrativa. A base resultante é compartilhada pelos Módulos 1 e 3.                                                                    |
| `dash_utils/cores.py`               | Centraliza a paleta utilizada nos gráficos e indicadores: cores neutras, situação da inscrição, rede de ensino e dependência administrativa.                                                                                       |
| `dash_utils/ufs.py`                 | Fornece a lista de UFs (`UFS`) e a função `nome_uf()` usadas nos filtros e nos textos da página.                                                                                                                                   |
| `dash_utils/config.py`              | Configuração de caminhos usada pelos carregadores para localizar os dados de consumo e os arquivos geográficos.                                                                                                                    |

Os demais utilitários existentes em `dash_utils/` (`data_loader.py`, `features_names.py`, `perf.py` e `config_dash.py`) pertencem à infraestrutura geral ou a outras páginas. A ausência de chamada direta no fluxo da Página 1 não significa que esses arquivos possam ser removidos.

## 3. Arquivos de estilo (`assets/`)

A organização atual separa os estilos estruturais compartilhados dos ajustes visuais específicos de cada página.

| Arquivo              | Responsabilidade                                                                                                                                                                       |
| -------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `assets/base.css`    | Base visual compartilhada pelas Páginas 1, 2 e futura Página 3: container geral, filtros, cabeçalhos, KPIs, cartões de conteúdo, notas metodológicas e comportamento responsivo comum. |
| `assets/pagina1.css` | Estilos exclusivos da Página 1, organizados por Módulos 1, 2 e 3, controles globais e ajustes responsivos.                                                                             |
| `assets/pagina2.css` | Estilos exclusivos da Página 2. Não compõe o visual da Página 1; seus seletores usam o prefixo `p2-` para manter o escopo separado.                                                    |

O Dash carrega automaticamente os arquivos CSS que estão em `assets/`. Por isso, os três arquivos podem aparecer nas requisições da prévia, mesmo quando um deles contém estilos exclusivos de outra página. A separação por classes `dash-*`, `p1-*` e `p2-*` evita interferência entre os estilos.

### 3.1. Blocos de `base.css`

| Bloco                   | O que organiza                                                            | Aplicação                                                                          |
| ----------------------- | ------------------------------------------------------------------------- | ---------------------------------------------------------------------------------- |
| Estrutura geral         | Largura, centralização, espaçamento externo, tipografia e cor-base.       | Container principal da página (`dash-app-container`).                              |
| Barra global de filtros | Disposição dos controles e rótulos, com quebra de linha em telas menores. | Filtros de UF, referência e ano (`dash-global-controls`, `dash-control`).          |
| Cabeçalho de página     | Hierarquia de título, identificador superior e subtítulo.                 | Cabeçalhos que utilizam `dash-page-header`, `dash-eyebrow` e `dash-page-subtitle`. |
| KPIs                    | Grade, cartão, título, valor e descrição dos indicadores.                 | Indicadores territoriais do Módulo 2 e componentes reutilizáveis.                  |
| Cartões e seções        | Bordas, fundo, espaçamento e tipografia dos títulos/subtítulos.           | Cartões de gráficos, mapa e painéis de conteúdo.                                   |
| Notas metodológicas     | Destaque visual para observações e limitações de cobertura.               | Notas dos módulos da Página 1.                                                     |
| Responsividade          | Redução de colunas dos KPIs e ajuste de cartões em telas menores.         | Componentes compartilhados `dash-*`.                                               |

### 3.2. Blocos de `pagina1.css`

| Bloco                       | O que organiza                                                            | Componentes afetados                                                  |
| --------------------------- | ------------------------------------------------------------------------- | --------------------------------------------------------------------- |
| M1 — cartão principal       | Organização vertical do conteúdo integrado.                               | Cartão do Módulo 1 (`p1-module1`, `p1-module`).                       |
| M1 — cabeçalho              | Título/subtítulo e destaque do total acumulado de participações.          | `p1-m1-header-row`, `p1-m1-header-title`, `p1-m1-total-*`.            |
| M1 — KPIs                   | Grade de três indicadores dinâmicos.                                      | `p1-m1-kpis` e componentes `dash-kpi-*`.                              |
| M1 — abas                   | Navegação entre as visões históricas de participação e presença.          | `p1a-visao-historica`, abas e painéis de gráfico.                     |
| M2 — mapa e ranking         | Distribuição lado a lado em telas largas e empilhamento em telas menores. | `p1t-mapa`, `p1t-ranking`, `p1-territory-grid`.                       |
| M2 — concentração           | Alinhamento do título, seletor da métrica e observação metodológica.      | `p1t-concentracao`, `p1t-concentracao-metrica`, `p1-concentration-*`. |
| M3 — identificação e cartão | Rótulo e largura do módulo de dependência.                                | `p1-module-label`, `p1-module3`.                                      |
| M3 — controles              | Organização dos controles de agrupamento e métrica.                       | `p1d-agrupamento`, `p1d-metrica`, `p1-m3-controls`.                   |
| M3 — notas                  | Separação entre resumo da última edição e nota metodológica.              | Textos associados a `p1d-grafico`.                                    |
| Filtros globais             | Grade de três filtros, com redução para duas e uma coluna.                | `p1-global-controls` e `dash-control`.                                |
| Responsividade              | Reorganização dos gráficos, cartões, cabeçalho e filtros.                 | Módulos 1, 2 e 3 em tablets e celulares.                              |

Os comentários internos do CSS documentam responsabilidade, módulo, IDs/classes atingidos e comportamento responsivo. Para ajustes localizados, deve-se começar pelo bloco do módulo correspondente, evitando alterar regras gerais em `base.css` quando a necessidade for exclusiva da Página 1.

## 4. Como os dados chegam aos módulos

A Página 1 utiliza três produtos principais, obtidos por meio de dois conjuntos de dados e da malha municipal.

### 4.1. Base municipal de participação

É carregada por `carregar_base_participacao_municipal(uf, referencia)`, em `dash_utils/territorio.py`.

- Prioriza o Parquet otimizado para a referência selecionada quando o manifesto está válido.
- Utiliza a base original como alternativa quando a variante otimizada não está disponível ou não atende às condições de validação.
- Alimenta o Módulo 2 e serve de origem para a série anual de participação do Módulo 1.

A função `calcular_serie_da_base_municipal(base)`, em `pages/pagina1_modulo1.py`, deriva a série do Módulo 1 a partir da base já carregada, evitando uma leitura adicional apenas para reconstruir os totais anuais.

### 4.2. Malha municipal

É carregada por `carregar_malha_municipal(uf)`, em `dash_utils/territorio.py`.

Fornece a tabela de municípios e o GeoJSON utilizados na visualização territorial. A malha é utilizada no mapa e nas rotinas que dependem da identificação dos municípios.

### 4.3. Base anual de presença e dependência

É carregada por `carregar_base_acesso_anual(uf, referencia)`, em `dash_utils/participacao_acesso.py`.

- Lê `painel_municipal.parquet` com projeção das colunas necessárias.
- Mantém os campos de presentes/ausentes e os campos de dependência administrativa usados na página.
- Agrega os indicadores anuais que alimentam a presença no Módulo 1 e a composição por dependência no Módulo 3.

A base original é utilizada porque os campos diretos de presença/ausência necessários aos primeiros anos não estão presentes em todas as variantes otimizadas utilizadas pelo projeto.

## 5. Fluxograma de carregamento e composição

```mermaid
flowchart TD
    A["prototipo_pagina01.py<br/>Filtros globais: UF, referência e ano"]
    A --> B["pages/pagina1_callbacks.py<br/>registrar_callbacks(app)"]
    B --> C["Callback inicial: renderizar_pagina()"]

    C --> D["carregar_base_participacao_municipal()"]
    C --> E["carregar_malha_municipal()"]
    C --> F["carregar_base_acesso_anual()"]

    D --> D1["dash_utils/territorio.py<br/>Base municipal por UF e ESC/PROVA"]
    D1 --> G["pages/pagina1_layout.py<br/>criar_layout_pagina1()"]
    E --> E1["dash_utils/territorio.py<br/>Malha municipal e GeoJSON"]
    E1 --> G
    F --> F1["dash_utils/participacao_acesso.py<br/>Presença e dependência agregadas"]
    F1 --> G

    G --> H["pages/pagina1_modulo1.py"]
    G --> I["pages/pagina1_modulo2.py"]
    G --> J["pages/pagina1_modulo3.py"]

    D1 --> H1["calcular_serie_da_base_municipal()"]
    H1 --> H
    F1 --> H
    D1 --> I
    E1 --> I
    F1 --> J

    K["pages/pagina1_componentes.py<br/>Cartões KPI e formatação"]
    K --> H
    K --> I
    K --> J

    B --> L["Callbacks de atualização"]
    L --> H
    L --> I
    L --> J

    M["assets/base.css<br/>Estilos compartilhados"] -.-> G
    N["assets/pagina1.css<br/>Estilos específicos p1-*"] -.-> H
    N -.-> I
    N -.-> J
```

### Leitura do fluxograma

- O protótipo cria os filtros globais e registra os callbacks.
- Ao selecionar UF ou referência, o callback inicial carrega a base municipal, a malha e a base anual de presença/dependência.
- `pagina1_layout.py` recebe os produtos prontos e compõe os módulos.
- O Módulo 1 obtém sua série de participação a partir da base municipal e usa a base anual complementar para a presença.
- O Módulo 2 utiliza base municipal e malha para mapa, ranking e concentração.
- O Módulo 3 utiliza a base anual de dependência.
- `pagina1_componentes.py` fornece cartões KPI e funções de formatação reutilizados pelos módulos.

## 6. Interações dos filtros e callbacks

Os callbacks estão concentrados em `pages/pagina1_callbacks.py` e são registrados por `registrar_callbacks(app)`.

| Callback                                 | Entradas principais                                                                                 | Saídas                                                                       | Efeito                                                                                             |
| ---------------------------------------- | --------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------- |
| `renderizar_pagina()`                    | UF (`p1t-uf`) e referência (`p1t-referencia`)                                                       | Conteúdo (`p1t-conteudo`), opções e valor do ano (`p1t-ano`)                 | Carrega as bases e monta os três módulos.                                                          |
| `atualizar_kpis_participacao_presenca()` | Aba (`p1a-visao-historica`) e ano (`p1t-ano`); dados KPI em `State`                                 | `p1a-kpis-dinamicos`                                                         | Alterna os três KPIs dinâmicos entre participação e presença e considera o ano selecionado.        |
| `atualizar_distribuicao()`               | Ano (`p1t-ano`) e métrica (`p1t-metrica`); UF e referência em `State`                               | Indicadores (`p1t-indicadores`), mapa (`p1t-mapa`) e ranking (`p1t-ranking`) | Atualiza os indicadores e as visualizações territoriais.                                           |
| `atualizar_concentracao()`               | Métrica de concentração (`p1t-concentracao-metrica`) e dados armazenados (`p1t-concentracao-dados`) | `p1t-concentracao`                                                           | Atualiza o gráfico do indicador de concentração selecionado.                                       |
| `atualizar_dependencia()`                | Agrupamento (`p1d-agrupamento`), métrica (`p1d-metrica`) e dados armazenados (`p1d-dados`)          | `p1d-grafico`                                                                | Alterna entre redes ou quatro categorias administrativas e entre valores percentuais ou contagens. |

### Resumo do comportamento dos filtros

| Controle                          | Módulos afetados                                                                                                                 |
| --------------------------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| UF e referência territorial       | Recarregam as bases e remontam os três módulos.                                                                                  |
| Ano global                        | Atualiza os KPIs dinâmicos do Módulo 1 e os indicadores, mapa e ranking do Módulo 2. Não recorta as séries históricas completas. |
| Aba do Módulo 1                   | Alterna entre os KPIs de participação e os KPIs de presença.                                                                     |
| Métrica do mapa                   | Alterna entre contagem de participantes e participação percentual no mapa e no ranking.                                          |
| Métrica de concentração           | Alterna entre HHI, Gini, Top 5 e Top 10.                                                                                         |
| Agrupamento e métrica do Módulo 3 | Alternam entre redes ou quatro categorias e entre percentual ou participantes.                                                   |

## 7. Cuidados de interpretação

- O total acumulado do Módulo 1 é a soma de registros anuais de participação; não representa pessoas únicas ao longo de todo o período.
- A taxa de presença utiliza como denominador a soma de presentes e ausentes com informação disponível (`informados`). A referência usada para identificar presença varia conforme o período e é indicada no gráfico.
- Os percentuais do Módulo 3 usam como denominador a soma das quatro dependências classificadas. A categoria não informada é apresentada separadamente e não é redistribuída entre as redes.
- A classificação por dependência administrativa não está disponível em 1998–2000; esses anos permanecem sem valores, em vez de serem representados como zero.
- `ESC` representa município da escola; `PROVA` representa município de aplicação. A disponibilidade temporal pode variar entre as referências.
- As métricas de concentração descrevem a distribuição territorial dos participantes entre municípios e devem ser interpretadas em conjunto com o universo selecionado e a métrica exibida.

## 8. Validação local da versão atual

Em 04/12/2026, a prévia integrada foi testada localmente para UF PA nas referências `ESC` e `PROVA`.

- Os três arquivos de estilo atuais (`base.css`, `pagina1.css` e `pagina2.css`) foram carregados.
- Os três módulos foram renderizados nas duas referências.
- A carga de `ESC` retornou 3.625 linhas municipais e 28 linhas anuais de acesso.
- A carga de `PROVA` retornou 1.339 linhas municipais e 18 linhas anuais de acesso.
- As atualizações de callbacks registradas no log retornaram HTTP 200, sem exceções registradas.

Essa validação confirma a execução da prévia e o carregamento dos dados para PA. Não substitui testes com todas as UFs disponíveis ou a validação da integração de produção.

## 9. Como executar a prévia integrada

A partir do diretório `app_render/` e do ambiente Python do projeto:

```bash
ARROW_DEFAULT_MEMORY_POOL=system \
ENEM_UFS_DISPONIVEIS=PA \
python prototipo_pagina01_completa.py
```

A prévia é servida localmente em `http://127.0.0.1:8053/`.

> Esta documentação descreve a prévia integrada validada localmente. O arquivo `app.py` permanece separado do ponto de entrada de teste; a integração da Página 01 ao fluxo de produção deve ser tratada como etapa própria.
