# 🖊️ ETL Data Pipeline: Papelaria Master 📊

<p align="center">
  <img src="https://img.shields.io/badge/MySQL-4479A1?style=for-the-badge&logo=mysql&logoColor=white" />
  <img src="https://img.shields.io/badge/Databricks-FF3621?style=for-the-badge&logo=databricks&logoColor=white" />
  <img src="https://img.shields.io/badge/Delta_Lake-012B61?style=for-the-badge&logo=apache&logoColor=white" />
  <img src="https://img.shields.io/badge/Apache_Spark-E25A1C?style=for-the-badge&logo=apachespark&logoColor=white" />
  <img src="https://img.shields.io/badge/Pandas-150458?style=for-the-badge&logo=pandas&logoColor=white" />
  <img src="https://img.shields.io/badge/Seaborn-3776AB?style=for-the-badge&logo=python&logoColor=white" />
  <a href="./LICENSE"><img src="https://img.shields.io/badge/License-MIT-5c5c5c?style=for-the-badge" /></a>
  <a href="https://github.com/MarcosWinther/etl-data-pipeline-mysql-databricks/actions/workflows/ci.yml">
    <img src="https://img.shields.io/github/actions/workflow/status/MarcosWinther/etl-data-pipeline-mysql-databricks/ci.yml?style=for-the-badge&branch=main&logo=githubactions&logoColor=white&label=CI" />
  </a>
</p>

<br>


## 📖 Sobre o Projeto
Este repositório apresenta um pipeline de dados de ponta a ponta (End-to-End) focado em uma rede de papelarias. O objetivo principal é demonstrar a movimentação de dados desde um ambiente transacional (**MySQL**) até a camada analítica no **Databricks**, utilizando a **Arquitetura de Medalhão** (Bronze, Silver e Gold).

O diferencial deste projeto é o tratamento de dados propositalmente "sujos" (datas inválidas, valores negativos, nulos, registros órfãos e divergências de subtotal), simulando os desafios reais de um Engenheiro de Dados.

Todas as regras de transformação e asserções de qualidade são **centralizadas em código versionado** (`src/`), e não nos notebooks: os notebooks apenas orquestram a execução das camadas.

<br>


## 🎯 Objetivos Estratégicos
- **Integridade**: Garantir que apenas dados válidos cheguem ao relatório final.
- **Escalabilidade**: Utilizar tabelas Delta para alta performance.
- **Visualização**: Gerar insights sobre o faturamento mensal e semestral para tomada de decisão.

<br>


## 🏗️ Arquitetura do Pipeline

1.  **Source (MySQL)**: Banco `papelaria_db` com clientes, produtos, pedidos e itens de pedido contendo inconsistências lógicas propositais.
2.  **Extração**: `sql/03_export_data.sql` exporta as tabelas para CSV (`INTO OUTFILE`, `utf8mb4`).
3.  **Bronze 🥉**: Leitura dos CSVs de um **Unity Catalog Volume** (`/Volumes/main/default/dados_papelaria`) como **texto puro** — sem inferência de schema e sem regras de negócio, nada é descartado — e gravação em tabelas Delta `main.default.bronze_*`.
4.  **Silver 🥈**: Transformações em **PySpark** centralizadas em `src/pipeline/transformations.py`: tipagem segura com `try_cast`, padronização de strings (`initcap`, `trim`, `upper`, `lower`), validações de domínio e integridade referencial. Asserções de `src/pipeline/quality.py` interrompem o pipeline em caso de chaves duplicadas ou nulas, ou de registros órfãos.
5.  **Gold 🥇**: `build_gold` aplica joins entre as tabelas Silver e monta a tabela fato `main.default.gold_vendas_papelaria`; pedidos **cancelados não compõem o faturamento**.
6.  **Analytics**: **Gráficos estáticos** (não dashboards interativos) gerados no notebook Gold com **Matplotlib** e **Seaborn** — faturamento mensal, por categoria e por semestre —, com a agregação feita no Spark antes da conversão para Pandas. Para visualização interativa, o caminho natural seria um AI/BI Dashboard sobre a tabela Gold.

```mermaid
flowchart LR
    A[(MySQL<br>papelaria_db)] -->|INTO OUTFILE utf8mb4| B[CSVs]
    B -->|upload| C[(UC Volume<br>dados_papelaria)]
    C -->|texto puro| D[🥉 Bronze<br>bronze_* Delta]
    D -->|transformations.py<br>+ quality.py| E[🥈 Silver<br>silver_* Delta]
    E -->|build_gold| F[🥇 Gold<br>gold_vendas_papelaria]
    F -->|agregação Spark<br>+ Pandas| G[📊 Insights<br>Matplotlib / Seaborn]
```

<br>


## 🧱 Modelo de Dados e Fluxo por Camada

Todas as tabelas residem no catálogo `main`, schema `default`. Fluxo de entrada e saída de cada camada:

| Camada | Entrada | Saída (tabelas) | Regras aplicadas |
| --- | --- | --- | --- |
| Bronze 🥉 | CSVs do Volume `/Volumes/main/default/dados_papelaria` (`clientes`, `produtos`, `pedidos`, `itens_pedido`) | `bronze_clientes`, `bronze_produtos`, `bronze_pedidos`, `bronze_itens_pedido` | Nenhuma: leitura como texto puro, nada descartado |
| Silver 🥈 | Tabelas `bronze_*` | `silver_clientes`, `silver_produtos`, `silver_pedidos`, `silver_itens_pedido` | Tipagem com `try_cast`, padronização de strings, validação de domínio e integridade referencial |
| Gold 🥇 | `silver_pedidos` + `silver_clientes` + `silver_itens_pedido` + `silver_produtos` | `gold_vendas_papelaria` | Joins da tabela fato; pedidos cancelados fora do faturamento |

**Colunas da fato Gold**: `id_pedido`, `id_item`, `data_pedido`, `id_cliente`, `cliente`, `estado`, `id_produto`, `produto`, `categoria`, `quantidade`, `preco_unit`, `faturamento`, `subtotal_divergente`.

O **faturamento** é a soma dos subtotais **calculados** (quantidade × preço unitário) dos itens de pedidos **não cancelados**.

<br>


## 🧪 Regras de Qualidade e Transformação

Centralizadas em `src/pipeline/`:

- **`transformations.py`** — transformações determinísticas das camadas Silver e Gold:
  - `clean_clients`: UF válida (27 estados), `data_cadastro` entre 2000-01-01 e a data atual, e-mail validado por regex (inválidos viram nulos, não descartam o registro).
  - `clean_products`: preço > 0 e estoque ≥ 0; outliers de preço (acima de R$ 1.000,00) são **sinalizados** (`indicador_preco_outlier`), não descartados.
  - `clean_orders`: status válido (`Concluído`, `Enviado`, `Processando`, `Cancelado`) e integridade com clientes da Silver (join `inner`).
  - `clean_order_items`: integridade com pedidos e produtos da Silver; o subtotal é **recalculado** e divergências acima de R$ 0,01 em relação ao valor de origem são sinalizadas (`subtotal_divergente`).
  - `build_gold`: monta a fato de vendas, excluindo pedidos cancelados do faturamento.
- **`quality.py`** — asserções reutilizáveis: `assert_no_duplicate_keys` (chaves nulas ou duplicadas), `assert_no_orphans` (integridade referencial) e `build_quality_summary` (fonte × aceitos × rejeitados).

Valores malformados não derrubam o job: `try_cast` os converte para nulo e as validações decidem se o registro é aceito.

### Resultados da validação (execução atual)

| Tabela | Bronze (fonte) | Silver (aceitos) | Rejeitados |
| --- | --- | --- | --- |
| clientes | 15 | 11 | 4 |
| produtos | 25 | 21 | 4 |
| pedidos | 25 | 20 | 5 |
| itens_pedido | 25 | 20 | 5 |

- As asserções de chaves (`assert_no_duplicate_keys`) passaram em todas as tabelas Silver, assim como as de integridade referencial (`assert_no_orphans`: pedidos → clientes, itens → pedidos, itens → produtos). O notebook 02 exibe ao final o relatório de qualidade (fonte × aceitos × rejeitados) gerado por `build_quality_summary`.
- Fato `gold_vendas_papelaria`: **20 linhas** (itens de pedidos não cancelados com integridade preservada).
- **1** produto com outlier de preço sinalizado (`indicador_preco_outlier`) — mantido, não descartado.
- **0** itens com divergência de subtotal (`subtotal_divergente`) na execução atual.

<br>


## 📂 Estrutura do Repositório

```text
etl-data-pipeline-mysql-databricks/
├── data/
│   └── raw/                     # CSVs exportados do MySQL
│       ├── clientes.csv
│       ├── produtos.csv
│       ├── pedidos.csv
│       └── itens_pedido.csv
├── notebooks/
│   ├── 01_bronze_layer.ipynb   # Bronze: ingestão bruta (texto puro) → Delta
│   ├── 02_silver_layer.ipynb   # Silver: transformações + asserções de qualidade
│   └── 03_gold_layer.ipynb     # Gold: fato de vendas + visualizações
├── sql/
│   ├── 01_create_table.sql     # DDL do banco papelaria_db
│   ├── 02_insert_data.sql      # Massa de dados (corretos + inconsistentes)
│   └── 03_export_data.sql      # Exportação CSV (INTO OUTFILE)
├── src/pipeline/
│   ├── __init__.py             # Pacote do pipeline
│   ├── transformations.py      # Regras Silver e Gold
│   └── quality.py              # Asserções de qualidade
├── tests/                      # Testes unitários (pytest)
│   ├── conftest.py             # Fixture de SparkSession
│   ├── test_transformations.py # Testes das regras Silver e Gold
│   └── test_quality.py         # Testes das asserções de qualidade
├── .github/workflows/ci.yml    # CI: testes a cada push/PR no main
├── LICENSE                     # Licença MIT
├── .gitignore                  # Filtro de arquivos desnecessários
├── requirements.txt            # Dependências para execução local e testes
└── README.md                   # Documentação principal
```

<br>


## 🚀 Como Reproduzir

### Pré-requisitos

- **MySQL 8.0+** instalado localmente.
- **Databricks** com Unity Catalog habilitado (catálogo `main`) e permissões para criar tabelas no schema `default` e um Volume.
- **Compute**: cluster com DBR 13+ ou Serverless — PySpark, Pandas e Matplotlib já vêm no runtime.

### 1. Banco MySQL (`papelaria_db`)

Execute os scripts na ordem:

1. `sql/01_create_table.sql` — cria o banco **`papelaria_db`** e as tabelas `clientes`, `produtos`, `pedidos` e `itens_pedido`.
2. `sql/02_insert_data.sql` — popula as tabelas com registros corretos e propositalmente inconsistentes.
3. `sql/03_export_data.sql` — exporta cada tabela para CSV (`INTO OUTFILE`, `utf8mb4`) no diretório permitido pelo `secure_file_priv` (ajuste os caminhos conforme seu ambiente).

### 2. Ambiente Databricks

1. Clone este repositório em um **Git Folder** do workspace (ou importe os notebooks manualmente).
2. Crie o Volume `/Volumes/main/default/dados_papelaria` e faça upload dos 4 CSVs (`clientes`, `produtos`, `pedidos`, `itens_pedido`).
3. Ajuste as variáveis de configuração nos notebooks:
   - `VOLUME_PATH` (notebook 01) → caminho do seu Volume.
   - `PROJECT_ROOT` (notebooks 02 e 03) → raiz do seu Git Folder (ex.: `/Workspace/Users/<seu_usuario>/etl-data-pipeline-mysql-databricks`).
   - `CATALOG` / `SCHEMA` (todos os notebooks) → destino das tabelas, se não usar `main.default`.

### 3. Execução

Execute os notebooks em ordem sequencial: `01_bronze_layer.ipynb` → `02_silver_layer.ipynb` → `03_gold_layer.ipynb`. A célula `%pip install seaborn` no notebook 03 instala a dependência de visualização no cluster.

### 4. Testes unitários (opcional, ambiente local)

As regras de `src/pipeline/` são cobertas por testes em `tests/`, executáveis fora do Databricks com uma SparkSession local:

`pytest tests/ -v`

O workflow [CI](.github/workflows/ci.yml) do GitHub Actions roda essa suíte automaticamente a cada push e pull request no branch `main`.

### Dependências: ambiente Databricks × ambiente local

- **No Databricks**: o `requirements.txt` **não é usado** — o ambiente Databricks possui seu próprio runtime, que já traz PySpark, Pandas e Matplotlib; o notebook 03 instala o Seaborn via `%pip`.
- **Localmente**: o `requirements.txt` descreve as dependências para executar as regras de `src/pipeline/` fora do Databricks: `pip install -r requirements.txt` (requer PySpark local; inclui `pytest` para os testes unitários).

<br>


## 📈 Insights Gerados

O pipeline final entrega visões claras sobre:
   - **Evolução Mensal:** Linha de tendência de faturamento.
   - **Performance por Categoria:** Comparativo entre as categorias de produto (Escolar, Escrita, Escritório, Eletrônicos, Papelaria e Suprimentos).
   - **Visão Semestral:** Comparativo de desempenho entre o 1º e o 2º semestre.

<br>


## 📄 Licença

Distribuído sob a licença [MIT](./LICENSE).

<br>


## 👨‍💻 Autor

<p>
    <img 
      align=left 
      margin=10 
      width=80 
      src="https://avatars.githubusercontent.com/u/44624583?v=4"
    />
    <p>&nbsp&nbsp&nbspMarcos Winther<br>
    &nbsp&nbsp&nbsp
    <a href="https://github.com/MarcosWinther">
    GitHub</a>&nbsp;|&nbsp;
    <a href="https://www.linkedin.com/in/marcoswinthersilva/">LinkedIn</a>
    </p>
</p>
<br/><br/>

---

⌨️ com 💜 por [Marcos Winther](https://github.com/MarcosWinther)
<br>

> ⭐ Se este projeto te ajudou ou foi interessante, considere dar uma estrela no repositório!