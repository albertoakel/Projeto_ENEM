# Página 02 — Perfil dos participantes e redes escolares

Esta documentação descreve a versão modularizada e validada da Página 02 no diretório `app_render/`. A página investiga como sexo, idade e dependência administrativa se relacionam à participação e ao desempenho no ENEM.

A Página 02 está organizada em quatro módulos:

1. **Módulo 1 — Composição sociodemográfica:** evolução da composição por sexo na faixa etária selecionada e distribuição etária por sexo no ano de referência.
2. **Módulo 2 — Desempenho por sexo:** evolução das médias por sexo, com indicadores de resumo e intervalo de confiança.
3. **Módulo 3 — Desempenho por faixa etária:** comparação do desempenho médio por sexo e faixa etária no período disponível.
4. **Módulo 4 — Desempenho por dependência administrativa:** evolução das médias nas redes Federal, Estadual, Municipal e Privada, com comparação entre rede pública e privada.

A prévia local é iniciada por `prototipo_pagina02.py`, na porta 8054. A aplicação é montada inicialmente; os callbacks atualizam apenas as saídas afetadas pelos filtros, preservando a estrutura dos quatro módulos.

## 1. Arquivos de entrada e composição

| Arquivo | Responsabilidade |
|---|---|
| `prototipo_pagina02.py` | Ponto de entrada da prévia Dash. Configura caminhos de dados, define UF/referência/ano iniciais, executa a carga inicial, compõe a página e registra os callbacks. |
| `pages/pagina2_dados.py` | Centraliza leitura e cache das fontes, preparação dos DataFrames, normalização histórica e agregações estatísticas usadas pelos quatro módulos. |
| `pages/pagina2_componentes.py` | Componentes visuais reutilizáveis na Página 2: legendas, estado sem dados, layout de figuras, cartões, formatação, notas, seções e KPIs. |
| `pages/pagina2_modulo1.py` | Apresentação do Módulo 1: evolução da composição por sexo na faixa selecionada e pirâmide etária do ano de referência. |
| `pages/pagina2_modulo2.py` | Apresentação do Módulo 2: evolução das médias por sexo, KPIs e indicação do ano de referência. |
| `pages/pagina2_modulo3.py` | Apresentação do Módulo 3: desempenho médio por sexo e faixa etária no período disponível, com IC95%. |
| `pages/pagina2_modulo4.py` | Apresentação do Módulo 4: KPIs de desempenho público/privado e gráfico histórico das quatro dependências. |
| `pages/pagina2_layout.py` | Compositor principal. Prepara as bases para a apresentação, calcula os resumos iniciais e monta os quatro módulos na ordem da página. |
| `pages/pagina2_callbacks.py` | Registra os sete callbacks interativos da Página 2 e encaminha as atualizações para os componentes correspondentes. |
| `pages/pagina02_perfil.py` | Ponte temporária de compatibilidade com o antigo módulo monolítico. Reexporta os nomes dos novos módulos; os novos imports devem apontar diretamente para `pagina2_*.py`. |

### Separação de responsabilidades

- `prototipo_pagina02.py` configura os caminhos, executa a carga inicial e inicia a aplicação.
- `pagina2_dados.py` concentra as operações com dados e a política de cache.
- `pagina2_layout.py` calcula os produtos necessários à montagem inicial e compõe os módulos.
- `pagina2_modulo1.py` a `pagina2_modulo4.py` cuidam da apresentação e das figuras de cada módulo.
- `pagina2_componentes.py` reúne elementos reutilizados pelos módulos.
- `pagina2_callbacks.py` registra as atualizações interativas sem recriar a página inteira.
- `pagina02_perfil.py` existe apenas como compatibilidade durante a transição; para novos desenvolvimentos, prefira os imports específicos.

## 2. Dependências compartilhadas e configuração

| Arquivo / módulo | Responsabilidade na Página 02 |
|---|---|
| `dash_utils/cores.py` | Centraliza a paleta de cores usada em sexo, dependência administrativa e elementos neutros dos gráficos. |
| `dash_utils/config_dash.py` | Centraliza mapeamentos, categorias e rótulos de configuração utilizados na Página 2 e potencialmente reutilizáveis por outras páginas. |
| `dash_utils/ufs.py` | Fornece a lista de UFs habilitadas (`UFS`) e a função `nome_uf()` usada nos filtros e textos da página. |
| `src/utils/features_names.py` | Fornece o loader `read_allfiles2()`, utilizado para carregar os produtos de consumo e a malha municipal. |
| `src/enem_pipeline/config.py` | Recebe, no ponto de entrada da prévia, os caminhos correspondentes à cópia de desenvolvimento. |

### 2.1. Constantes centralizadas em `dash_utils/config_dash.py`

As seguintes constantes foram retiradas das definições locais da Página 2 e centralizadas em `dash_utils/config_dash.py`:

| Constante | Responsabilidade |
|---|---|
| `MAPA_FAIXA_5` | Converte os códigos originais de faixa etária para os cinco grupos etários utilizados na apresentação. |
| `ORDEM_FAIXAS` | Define a ordem de exibição das cinco faixas etárias. |
| `DISCIPLINAS` | Relaciona os rótulos apresentados ao usuário aos códigos das disciplinas. |
| `DEPENDENCIAS` | Define as quatro categorias administrativas e sua ordem: Federal, Estadual, Municipal e Privada. |
| `ROTULOS_DEPENDENCIA` | Relaciona os códigos de dependência aos nomes exibidos nos gráficos e indicadores. |
| `ROTULOS_FAIXA_CURTOS` | Define os rótulos abreviados das cinco faixas etárias utilizados nos controles e legendas. |

O módulo que consome essas configurações importa os nomes diretamente do utilitário compartilhado:

```python
from dash_utils.config_dash import (
    MAPA_FAIXA_5,
    ORDEM_FAIXAS,
    DISCIPLINAS,
    DEPENDENCIAS,
    ROTULOS_DEPENDENCIA,
    ROTULOS_FAIXA_CURTOS,
)
```

Com isso, os mapeamentos não precisam ser redefinidos localmente nos módulos da Página 2. Outras constantes específicas do processamento da página, como a faixa etária padrão e os parâmetros de harmonização histórica, permanecem em `pagina2_dados.py`.

## 3. Arquivo de entrada e inicialização

### `prototipo_pagina02.py`

O protótipo executa a Página 02 isoladamente e não altera `app.py`, a Página 01 ou o fluxo de produção.

Responsabilidades:

1. Define os diretórios da cópia de desenvolvimento (`APP_DIR`, `REPO_DIR` e `SRC_DIR`).
2. Inclui `src/` no `sys.path`, quando necessário, para importar `enem_pipeline` e `utils`.
3. Localiza o diretório de dados procurando `consumo/uf=<UF>/painel_municipal.parquet` primeiro em `app_render/data` e depois no diretório pai.
4. Importa `enem_pipeline.config` e atualiza `PROJECT_ROOT`, `DATA_DIR` e `CONSUMO_DIR` para apontarem à cópia de desenvolvimento.
5. Define as UFs disponíveis e os valores-padrão de UF e referência.
6. Carrega inicialmente os produtos `grupo` e `dsp` por `carregar_fontes()`.
7. Obtém os anos disponíveis por `anos_referencia()` e define o ano inicial.
8. Cria o layout uma única vez por `criar_layout_pagina2()`.
9. Registra os sete callbacks por `registrar_callbacks()`.
10. Inicia o servidor Dash na porta 8054.

### Variáveis de ambiente utilizadas

| Variável | Uso |
|---|---|
| `ARROW_DEFAULT_MEMORY_POOL` | Configuração do Memory Pool do PyArrow; o comando de prévia utilizado define `system`. |
| `ENEM_UFS_DISPONIVEIS` | Lista de UFs liberadas na prévia, separadas por vírgula. O padrão do arquivo é `PA`. |
| `ENEM_UF_PADRAO` | UF selecionada inicialmente. Se não estiver entre as UFs disponíveis, utiliza a primeira UF habilitada. |
| `ENEM_REFERENCIA_PADRAO` | Referência territorial inicial. Aceita `ESC` ou `PROVA`; o padrão é `ESC`. |

## 4. Carregamento, cache e preparação dos dados

### 4.1. Função `carregar_fontes(uf, referencia)`

Local: `pages/pagina2_dados.py`.

A função centraliza o acesso às fontes efetivamente utilizadas pela Página 2 e retorna uma tupla com dois DataFrames:

- `grupo`: desempenho por grupo escolar, utilizado no Módulo 4;
- `dsp`: desempenho e contagens por sexo, faixa etária e disciplina, utilizados nos Módulos 1, 2 e 3.

A leitura física é realizada por `_carregar_fontes_cacheado(uf, referencia)`, que chama `read_allfiles2(uf, P=referencia)` e extrai somente `grupo` e `dsp` da resposta do loader. O produto `painel` não é mais mantido no cache da Página 2, pois a composição da participação por dependência foi retirada do Módulo 4 e já é apresentada na Página 1.

### 4.2. Cache compartilhado e concorrência

O carregamento utiliza duas proteções complementares em `pagina2_dados.py`:

- `lru_cache(maxsize=4)`, que mantém até quatro combinações de UF e referência em cache;
- `RLock`, que envolve a consulta ao cache e serializa chamadas concorrentes.

O `lru_cache`, sozinho, não impede que múltiplas threads executem simultaneamente a função subjacente quando a chave ainda não existe no cache. Como os callbacks podem solicitar a mesma UF/referência em paralelo, o bloqueio externo garante que a primeira chamada execute a leitura física e que as demais aguardem e reutilizem o resultado armazenado.

As funções de preparação (`_preparar_grupo` e `_preparar_dsp`) trabalham sobre cópias dos DataFrames, preservando os produtos brutos compartilhados no cache.

A validação local da otimização, em 04/12/2026, confirmou uma única sequência de leitura de Parquets e shapefile na troca de `ESC` para `PROVA`, seguida da atualização dos quatro módulos. O cache também foi reutilizado ao retornar à referência já carregada.

### 4.3. Função `anos_referencia(uf, referencia)`

Obtém os anos disponíveis a partir de `dsp`, utilizando `REDACAO` como referência única para evitar contar o participante repetidamente por disciplina. Quando a coluna `n_participantes` está disponível, considera somente os registros com contagem informada. A função usa `carregar_fontes()`, portanto também se beneficia do cache compartilhado.

### 4.4. Loader `read_allfiles2()`

Local: `src/utils/features_names.py`.

O loader é compartilhado com a infraestrutura de dados do dashboard e não foi criado exclusivamente para a Página 2. Ele disponibiliza os produtos `painel`, `faixa`, `grupo` e `dsp`, além da malha municipal. Após a retirada do gráfico de participação do Módulo 4, a Página 2 extrai e mantém em cache somente `grupo` e `dsp`.

| Produto | Uso na Página 2 |
|---|---|
| `painel` | Não é mais utilizado pelos módulos da Página 2; permanece como produto do loader compartilhado e não é mantido no cache desta página. |
| `grupo` | Desempenho por dependência administrativa, utilizado no Módulo 4. |
| `dsp` | Sexo, faixa etária, composição e desempenho dos Módulos 1, 2 e 3. |
| `faixa` | É carregado pelo loader genérico, mas não é extraído por `carregar_fontes()` na Página 2. |
| `shape` | A malha municipal é carregada pelo loader genérico, mas não é extraída por `carregar_fontes()` na Página 2. |

A leitura dos produtos adicionais decorre do caráter compartilhado do loader. Isso não significa que possam ser removidos sem avaliar os outros consumidores de `read_allfiles2()`.

### 4.5. Preparação específica da Página 2

Local: `pages/pagina2_dados.py`.

| Função | Preparação realizada |
|---|---|
| `_normalizar_texto()` | Remove diacríticos, converte texto para maiúsculas e normaliza espaços nas categorias textuais. |
| `_preparar_dsp()` | Valida colunas, converte ano, sexo, faixa etária, disciplina, participantes, notas válidas, média e desvio-padrão; aplica o mapeamento para cinco faixas etárias. |
| `_mapear_dependencia()` | Reconhece as categorias Federal, Estadual, Municipal e Privada a partir dos códigos e rótulos originais. Não infere uma categoria a partir de campos não relacionados. |
| `_preparar_grupo()` | Valida e normaliza grupo, tipo de grupo, disciplina, média, desvio-padrão e notas válidas; seleciona registros de escola com dependência reconhecida e notas válidas positivas. |

## 5. Harmonização histórica e agregações

### 5.1. Harmonização da escala antiga

Os Módulos 2, 3 e 4 utilizam médias em escala comparável. Para Redação e Prova objetiva entre 1998 e 2008, a preparação multiplica `media` e `std` por 10 antes das agregações.

- Disciplinas: `REDACAO` e `OBJETIVA`.
- Período: 1998 a 2008, inclusive.
- Campos alterados: `media` e `std`.
- Contagens (`n_validos` e `n_participantes`): não são alteradas.

No produto `dsp`, a normalização ocorre em `_preparar_dsp()`. No produto `grupo`, usado pelo Módulo 4, ocorre em `_preparar_grupo()`. A transformação antecede as agregações para que médias e intervalos derivados dos desvios-padrão utilizem a escala harmonizada.

### 5.2. Média ponderada e IC95%

A função `_agregar_media_ponderada()` é compartilhada pelos cálculos de desempenho. A média ponderada é calculada por:

\[
\bar{x}_w = \frac{\sum_i \bar{x}_i n_i}{\sum_i n_i}
\]

em que \(\bar{x}_i\) é a média do grupo e \(n_i\) é a quantidade de notas válidas (`n_validos`).

A estimativa de variância combina a dispersão intragrupo, obtida dos desvios-padrão (`std`), e a variabilidade entre as médias dos grupos. O erro usado no intervalo de 95% é:

\[
E = 1{,}96 \frac{\sqrt{s^2}}{\sqrt{N}}
\]

O intervalo é apresentado como média agregada ± erro. Quando a informação de desvio-padrão não está completa para os grupos considerados, o intervalo é omitido.

## 6. Organização funcional dos módulos

### 6.1. Módulo 1 — Composição sociodemográfica

**Objetivo:** acompanhar a composição por sexo ao longo do tempo para uma faixa etária selecionada e comparar a distribuição das cinco faixas dentro de cada sexo no ano de referência.

**Componentes:**

- Gráfico de evolução percentual da composição por sexo para a faixa etária selecionada.
- Seletor de faixa etária que controla somente o gráfico de evolução.
- Pirâmide etária espelhada por sexo, para o ano de referência.
- Legenda externa e nota metodológica.

**Funções principais:**

- `_figura_composicao_sexo_faixa()` — agrega contagens anuais por sexo e calcula a participação percentual dentro do total anual da faixa selecionada.
- `_figura_piramide()` — agrega participantes por sexo e faixa etária no ano selecionado e calcula percentuais dentro de cada sexo.
- `criar_layout_modulo1()` — monta o seletor, os dois gráficos e a nota metodológica.

**Regras de interpretação:**

- `REDACAO` é utilizada como referência única para contar participantes, evitando contar a mesma pessoa repetidamente por disciplina.
- A pirâmide responde somente ao ano de referência, não ao seletor de faixa etária.
- A largura das barras representa o percentual da faixa dentro do total observado para cada sexo; as contagens absolutas aparecem no tooltip.
- O cruzamento por sexo e faixa etária está disponível no período indicado pela própria nota do módulo.

### 6.2. Módulo 2 — Desempenho por sexo

**Objetivo:** comparar a evolução das médias de desempenho de participantes do sexo feminino e masculino na disciplina selecionada.

**Componentes:**

- Seletor de disciplina.
- KPIs de resumo por sexo e diferença entre as médias.
- Série histórica das médias por sexo, com bandas de IC95% quando disponíveis.
- Indicação do ano de referência na série, quando o ano está disponível para a disciplina.

**Funções principais:**

- `_agregar_desempenho_sexo()` — agrega por ano e sexo, ponderando por notas válidas.
- `_subtitulo_desempenho_sexo()` — informa a cobertura temporal da série.
- `_figura_desempenho_sexo()` — constrói a série temporal e os intervalos de confiança.
- `_criar_kpis_sexo()` — monta os indicadores do módulo.
- `criar_layout_modulo2()` — compõe os controles, KPIs, gráfico e nota.

**Regras de interpretação:**

- As médias são ponderadas por `n_validos`.
- Os indicadores de resumo representam o período disponível, não apenas o ano de referência.
- O ano de referência funciona como marcador visual quando pertence à série da disciplina escolhida.
- Redação e Prova objetiva em 1998–2008 são harmonizadas antes da agregação.

### 6.3. Módulo 3 — Desempenho por faixa etária

**Objetivo:** comparar o desempenho médio entre as faixas etárias e os sexos ao longo do período disponível para a disciplina selecionada.

**Componentes:**

- Faixa informativa com a média ponderada e o período utilizado.
- Gráfico espelhado por sexo e faixa etária.
- Barras de erro com IC95%, quando disponíveis.
- Tooltip com notas válidas e estatísticas associadas.

**Funções principais:**

- `_agregar_desempenho_faixa()` — agrega por sexo e faixa etária no período disponível.
- `_subtitulo_desempenho_faixa()` — explicita a disciplina e a cobertura temporal.
- `_figura_desempenho_faixa()` — gera a comparação por sexo e faixa etária.
- `criar_layout_modulo3()` — compõe a faixa de resumo, o gráfico e a nota.

**Regras de interpretação:**

- Cada combinação de sexo e faixa etária resume todo o período disponível para a disciplina.
- A média é ponderada por `n_validos`.
- Feminino é representado à esquerda e Masculino à direita.
- As barras de erro indicam o IC95%; a quantidade de notas válidas fica disponível no tooltip.
- A normalização histórica ocorre antes da agregação.

### 6.4. Módulo 4 — Desempenho por dependência administrativa

**Objetivo:** comparar a evolução das médias de desempenho nas redes Federal, Estadual, Municipal e Privada, aprofundando a análise de diferenças entre dependências.

A composição da participação por rede não integra mais este módulo, pois essa informação já é apresentada no Módulo 3 da Página 1. A Página 2 passa a concentrar o Módulo 4 exclusivamente no desempenho.

**Componentes:**

- Três KPIs em um único grupo:
  - **Média pública:** média ponderada das dependências Federal, Estadual e Municipal;
  - **Média privada:** média ponderada da dependência Privada;
  - **Gap público − privado:** diferença entre as duas médias.
- Um gráfico de linhas em largura integral, com a evolução das médias nas quatro dependências.
- Tooltip por ano com a média da dependência, notas válidas, média pública, média privada e gap anual.
- Legenda das quatro dependências e chave visual para o trecho histórico tracejado, além de cabeçalho e nota metodológica.

**Funções principais:**

- `_comparacao_anual_dependencia()` — calcula, em cada ano, as médias pública e privada e o gap, ponderando por `n_validos`;
- `_resumo_dependencia()` — calcula os KPIs para todo o período comum entre as redes pública e privada, ponderando por `n_validos`;
- `_agregar_desempenho_dependencia()` — agrega médias por ano e dependência;
- `_criar_kpis_dependencia()` — monta os três KPIs de desempenho;
- `_figura_desempenho_dependencia()` — constrói as quatro séries, diferencia a escala histórica com linha tracejada e inclui o gap anual nos tooltips;
- `criar_layout_modulo4()` — reúne os KPIs, o gráfico e a nota metodológica.

**Regras de interpretação:**

- O gráfico mantém as quatro dependências administrativas separadas.
- As médias são agregadas a partir dos municípios e ponderadas por `n_validos`.
- Os três KPIs representam todo o período comum disponível entre as redes pública e privada, e não somente o ano de referência. A média pública reúne Federal, Estadual e Municipal; a privada considera a categoria Privada.
- O período comum inclui os anos em que há notas válidas para ambos os grupos. As médias gerais são ponderadas pelo total de notas válidas acumuladas nesse intervalo.
- O gap é calculado como média pública menos média privada. Valor negativo indica média privada superior.
- O tooltip de cada ponto apresenta a média da dependência, notas válidas, média pública do ano, média privada do ano e gap anual.
- A linha vertical pontilhada identifica o ano de referência e não altera os KPIs.
- Para Redação e Prova Objetiva, médias e desvios-padrão de 1998–2008 são multiplicados por 10 para harmonizar a escala. Esse trecho histórico é exibido com linha tracejada; a partir de 2009, a linha é contínua.

## 7. Layout e fluxo de composição

A função `criar_layout_pagina2()` em `pages/pagina2_layout.py` recebe `grupo` e `dsp`, além de UF, referência, ano, disciplina e faixa etária.

A função:

1. Prepara cada DataFrame uma vez para a montagem inicial (`_preparar_grupo` e `_preparar_dsp`).
2. Valida a faixa etária selecionada e utiliza o padrão quando necessário.
3. Calcula as agregações iniciais de desempenho por sexo, faixa e dependência.
4. Cria os KPIs dos Módulos 2 e 4. No Módulo 4, os indicadores usam todo o período comum disponível entre as redes pública e privada.
5. Monta o cabeçalho contextual e os quatro módulos na ordem da página.
6. Devolve um container com a classe `dash-page p2-page`.

O layout é montado inicialmente no protótipo. Os callbacks atualizam os componentes específicos sem substituir o container completo.

### Fluxograma de arquivos, carregamento e composição

```mermaid
flowchart TD
    A["prototipo_pagina02.py<br/>Configura caminhos e filtros"]
    A --> B["pages/pagina2_dados.py<br/>carregar_fontes()"]
    B --> C["read_allfiles2(uf, P=referencia)<br/>src/utils/features_names.py"]
    C --> D["Produtos do loader<br/>painel · faixa · grupo · dsp · shape"]
    D --> E["Seleciona somente grupo e dsp"]
    E --> F["Cache lru_cache + RLock<br/>chave: UF e referência"]
    F --> G["pages/pagina2_layout.py<br/>criar_layout_pagina2()"]
    G --> H["Preparação e agregações<br/>pages/pagina2_dados.py"]
    H --> I["pages/pagina2_componentes.py<br/>KPIs, legendas, cartões e notas"]

    G --> M1F["pages/pagina2_modulo1.py"]
    G --> M2F["pages/pagina2_modulo2.py"]
    G --> M3F["pages/pagina2_modulo3.py"]
    G --> M4F["pages/pagina2_modulo4.py"]
    M1F --> M1["MÓDULO 1<br/>Composição sociodemográfica"]
    M2F --> M2["MÓDULO 2<br/>Desempenho por sexo"]
    M3F --> M3["MÓDULO 3<br/>Desempenho por faixa etária"]
    M4F --> M4["MÓDULO 4<br/>Desempenho por dependência"]

    A --> CB["pages/pagina2_callbacks.py<br/>registrar_callbacks(app)"]
    CB --> R["Atualizações específicas<br/>dos sete callbacks"]
    R --> B
    R --> M1
    R --> M2
    R --> M3
    R --> M4

    CFG["dash_utils/config_dash.py<br/>Constantes e rótulos"] --> H
    CORES["dash_utils/cores.py<br/>Paleta"] --> I
    CSS["assets/base.css + assets/pagina2.css"] -.-> M1
    CSS -.-> M2
    CSS -.-> M3
    CSS -.-> M4
```

### Leitura do fluxograma

- O protótipo configura o caminho da cópia de desenvolvimento, carrega as fontes iniciais e chama o compositor.
- `carregar_fontes()` consulta o cache protegido por `RLock`. Em caso de cache miss, chama `read_allfiles2()` e mantém em cache somente `grupo` e `dsp`, que são os produtos usados pela Página 2.
- `pagina2_layout.py` prepara os produtos e monta os quatro módulos.
- Os callbacks utilizam `carregar_fontes()` para obter os produtos necessários; uma mudança de referência que dispare callbacks em paralelo não repete a leitura física para a mesma chave UF/referência.
- `dash_utils/config_dash.py` fornece configurações e rótulos; `dash_utils/cores.py` fornece a paleta de gráficos e elementos visuais.
- `base.css` fornece a estrutura compartilhada e `pagina2.css` contém os ajustes específicos da Página 2.

## 8. Filtros e callbacks

Os sete callbacks estão concentrados em `pages/pagina2_callbacks.py` e são registrados por `registrar_callbacks(app, ...)`.

| Callback | Entradas (`Input`) | Saídas (`Output`) | Efeito |
|---|---|---|---|
| `atualizar_opcoes_ano()` | UF (`p2-uf`) e referência (`p2-referencia`); ano atual como `State` | Opções e valor de `p2-ano` | Recalcula os anos disponíveis usando `REDACAO` e mantém o ano atual quando possível; caso contrário, seleciona o último disponível. |
| `atualizar_composicao_faixa()` | Faixa (`p2-faixa-idade`), UF e referência | `p2-evolucao-sexo-faixa` | Atualiza somente a evolução temporal do Módulo 1. |
| `atualizar_piramide()` | Ano (`p2-ano`), UF e referência | `p2-piramide-sexo` e `p2-ano-valor` | Atualiza a pirâmide do Módulo 1 e o ano exibido no cabeçalho. |
| `atualizar_contexto()` | UF e referência | `p2-contexto` | Atualiza somente o contexto textual da página. |
| `atualizar_desempenho_sexo()` | Disciplina (`p2-disciplina`), ano, UF e referência | `p2-subtitulo-sexo`, `p2-kpis-sexo` e `p2-desempenho-sexo` | Atualiza KPIs e série de desempenho por sexo. |
| `atualizar_desempenho_faixa()` | Disciplina, UF e referência | `p2-subtitulo-faixa` e `p2-desempenho-faixa` | Atualiza o desempenho por sexo e faixa etária. |
| `atualizar_desempenho_dependencia()` | Disciplina, ano, UF e referência | `p2-kpis-dependencia` e `p2-desempenho-dependencia` | Atualiza os KPIs do período comum completo e a série de desempenho; o ano selecionado move apenas o marcador vertical de referência. |

### Resumo do comportamento dos filtros

| Controle | Módulos afetados |
|---|---|
| UF e referência territorial | Atualizam as fontes e os módulos que dependem delas. |
| Ano de referência | Atualiza a pirâmide e o ano no cabeçalho (M1), a referência da série por sexo (M2) e somente o marcador vertical do gráfico de desempenho por dependência (M4). Os KPIs do M4 não variam com o ano selecionado. |
| Faixa etária | Atualiza somente a evolução temporal por sexo do M1. |
| Disciplina | Atualiza os módulos de desempenho 2, 3 e 4. |

## 9. Arquivos de estilo (`assets/`)

A Página 2 utiliza `base.css` e `pagina2.css`.

| Arquivo | Responsabilidade |
|---|---|
| `assets/base.css` | Estrutura geral, filtros globais, container, componentes compartilhados e regras responsivas comuns. |
| `assets/pagina2.css` | Layout específico dos quatro módulos, legendas, grades, KPIs, cabeçalhos de gráficos, dimensões dos plots e comportamento responsivo. |
| `assets/pagina1.css` | Folha específica da Página 1. É carregada automaticamente pelo Dash, mas seus seletores `p1-*` não se destinam à Página 2. |

### 9.1. Blocos de `pagina2.css`

| Bloco | O que organiza | Componentes afetados |
|---|---|---|
| Estrutura da composição | Distribuição em colunas da evolução por sexo e da pirâmide. | `p2-composicao-grid`, colunas e nota do M1. |
| M1 — legendas e seletor | Posicionamento das legendas externas e do seletor de faixa etária. | `p2-composicao-legenda-*`, `p2-faixa-evolucao-*`. |
| M2 e M3 — grade | Proporção e empilhamento dos dois cartões de desempenho. | `p2-desempenho-grid`. |
| M4 — KPIs | Organização de três indicadores de desempenho em um único grupo. | `p2-kpis-dependencia`, `p2-kpi-grupo-titulo`, `p2-kpi-grupo-cartoes`. |
| M4 — gráfico | Cabeçalho e legendas externas; gráfico de linhas em largura integral e chave visual para o trecho histórico tracejado. | `p2-dependencia-conteudo`, `p2-dependencia-col`, `p2-dependencia-grafico-*`, `p2-serie-historica-legenda`, `p2-desempenho-dependencia`. |
| M2 e M3 — alinhamento | Altura e alinhamento de cartões, subtítulos e notas inferiores. | `p2-secao-sexo`, `p2-secao-faixa` e classes auxiliares. |
| M2 — seletor e KPIs | Seletor de disciplina à esquerda e KPIs de sexo à direita. | `p2-sexo-controles`, `p2-sexo-disciplina`, `p2-kpis-sexo`. |
| M2 e M3 — cabeçalhos e legendas | Reserva de espaço e alinhamento entre títulos e legendas. | `p2-sexo-grafico-cabecalho`, `p2-faixa-grafico-cabecalho`, `p2-grafico-legenda`. |
| M3 — faixa de resumo e plot | Faixa informativa, altura do gráfico e alinhamento das notas. | `p2-faixa-resumo`, `p2-faixa-corpo`, `p2-faixa-nota`. |
| Responsividade | Empilhamento de colunas e reorganização de KPIs/controles em telas menores. | Breakpoints de 1200, 1150, 980, 640 e 420 px, conforme o bloco. |

Os comentários dos CSS registram a finalidade de cada bloco. Para um ajuste visual específico, localize primeiro o módulo e a classe `p2-*` correspondente; alterações compartilhadas devem ficar em `base.css`.

## 10. Cuidados de interpretação

- A contagem de participantes nos gráficos de composição do Módulo 1 utiliza `REDACAO` como referência única.
- A faixa etária selecionada no Módulo 1 não altera a pirâmide etária; a pirâmide responde ao ano de referência.
- Os KPIs do Módulo 2 representam médias ponderadas do período disponível, não apenas do ano selecionado.
- O Módulo 3 também resume o período disponível e pode ter cobertura distinta entre faixas etárias.
- Os intervalos de confiança dependem da disponibilidade dos desvios-padrão dos grupos considerados.
- A composição da participação por dependência administrativa é apresentada na Página 1. Na Página 2, o Módulo 4 trata somente da evolução do desempenho por dependência.
- Os KPIs do Módulo 4 agregam Federal, Estadual e Municipal como rede pública e comparam essa média com a rede privada, considerando o período comum completo disponível. O gráfico histórico mantém as quatro categorias separadas e o tooltip apresenta o gap anual.
- As médias de Redação e Prova Objetiva entre 1998 e 2008 são harmonizadas por multiplicação por 10 para comparação com a escala posterior; no Módulo 4, esse trecho aparece tracejado e o período posterior aparece contínuo.
- `ESC` representa município da escola; `PROVA` representa local de prova. A disponibilidade pode variar conforme a UF e a referência.

## 11. Validação local da versão atual

Em 04/12/2026, a versão modular anterior à retirada da composição do Módulo 4 foi testada localmente para UF PA nas referências `ESC` e `PROVA`.

- Os arquivos `base.css`, `pagina1.css` e `pagina2.css` foram carregados.
- Os quatro módulos responderam às alterações de referência, ano, faixa etária e disciplina.
- Os callbacks retornaram HTTP 200 nas atualizações registradas.
- Na troca `ESC` → `PROVA`, houve uma única sequência de leitura dos Parquets e do shapefile, seguida da atualização dos módulos.
- O bloqueio `RLock` junto do `lru_cache` evitou as quatro leituras simultâneas que ocorriam antes da otimização.

### Ajustes posteriores do Módulo 4

O Módulo 4 foi simplificado para tratar exclusivamente do desempenho por dependência administrativa. Foram retirados os três indicadores de participação e o gráfico de composição por rede, pois esse conteúdo já está apresentado no Módulo 3 da Página 1. Permaneceram os três KPIs de desempenho (média pública, média privada e gap) e o gráfico de linhas das quatro dependências, agora em largura integral.

Nesta atualização, os KPIs passaram a resumir o período comum completo entre as redes pública e privada, com ponderação por `n_validos`. O ano selecionado move somente o marcador vertical do gráfico. Os tooltips agora apresentam as médias pública e privada e o gap anual. Para Redação e Prova Objetiva, os trechos normalizados de 1998–2008 são tracejados; as séries de 2009 em diante são contínuas. A linha vertical pontilhada que marca o ano de referência foi mantida e tem função distinta.

A atualização passou por compilação sintática, testes unitários da ponderação no período comum, ausência de anos comparáveis, KPIs, tooltip, gap anual, estilos de linha para Redação e Prova Objetiva e estrutura do layout. **A validação final no navegador desta versão ajustada ainda deve ser realizada localmente**, testando `ESC` e `PROVA`, todas as disciplinas disponíveis e a atualização do ano de referência.

As validações locais não substituem testes com todas as UFs disponíveis ou a validação da integração de produção.

## 12. Como executar a prévia integrada

A partir do diretório `app_render/` e do ambiente Python do projeto:

```bash
ARROW_DEFAULT_MEMORY_POOL=system \
ENEM_UFS_DISPONIVEIS=PA \
python prototipo_pagina02.py
```

A prévia é servida localmente em `http://127.0.0.1:8054/`.

> O arquivo `app.py` permanece separado do ponto de entrada da prévia. A integração da Página 02 ao fluxo de produção deve ser tratada como etapa própria.
