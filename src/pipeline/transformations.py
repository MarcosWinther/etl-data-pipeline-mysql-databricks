
"""Transformações determinísticas das camadas Silver e Gold."""

from pyspark.sql import DataFrame
from pyspark.sql import functions as F

VALID_STATES = [
    "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA",
    "MT", "MS", "MG", "PA", "PB", "PR", "PE", "PI", "RJ", "RN",
    "RS", "RO", "RR", "SC", "SP", "SE", "TO",
]
VALID_ORDER_STATUSES = ["Concluído", "Enviado", "Processando", "Cancelado"]
PRICE_OUTLIER_THRESHOLD = 1000.00


def _try_cast(column: str, data_type: str):
    """Converte sem interromper o job quando encontra valores malformados."""
    return F.expr(f"try_cast(`{column}` AS {data_type})")


def clean_clients(df: DataFrame, as_of_date: str) -> DataFrame:
    """Normaliza clientes e remove registros sem chave ou dados essenciais válidos."""
    cleaned = (
        df
        .withColumn("id_cliente", _try_cast("id_cliente", "BIGINT"))
        .withColumn("nome", F.initcap(F.trim(F.col("nome"))))
        .withColumn("email", F.lower(F.trim(F.col("email"))))
        .withColumn("estado", F.upper(F.trim(F.col("estado"))))
        .withColumn("data_cadastro", _try_cast("data_cadastro", "DATE"))
    )

    valid = cleaned.filter(
        F.col("id_cliente").isNotNull()
        & F.col("nome").isNotNull()
        & (F.length("nome") > 0)
        & F.col("estado").isin(VALID_STATES)
        & F.col("data_cadastro").isNotNull()
        & (F.col("data_cadastro") >= F.lit("2000-01-01").cast("date"))
        & (F.col("data_cadastro") <= F.lit(as_of_date).cast("date"))
    )

    valid_email = F.col("email").rlike(
        r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$"
    )
    return valid.withColumn(
        "email",
        F.when(valid_email, F.col("email")).otherwise(F.lit(None).cast("string")),
    )


def clean_products(df: DataFrame) -> DataFrame:
    """Valida produtos; mantém outliers sinalizados para não descartar dados arbitrariamente."""
    cleaned = (
        df
        .withColumn("id_produto", _try_cast("id_produto", "BIGINT"))
        .withColumn("nome", F.initcap(F.trim(F.col("nome"))))
        .withColumn("categoria", F.initcap(F.trim(F.col("categoria"))))
        .withColumn("unidade", F.upper(F.trim(F.col("unidade"))))
        .withColumn("preco", _try_cast("preco", "DECIMAL(12,2)"))
        .withColumn("estoque", _try_cast("estoque", "INT"))
    )

    valid = cleaned.filter(
        F.col("id_produto").isNotNull()
        & F.col("nome").isNotNull()
        & (F.length("nome") > 0)
        & F.col("categoria").isNotNull()
        & (F.length("categoria") > 0)
        & F.col("unidade").isNotNull()
        & (F.length("unidade") > 0)
        & F.col("preco").isNotNull()
        & (F.col("preco") > 0)
        & F.col("estoque").isNotNull()
        & (F.col("estoque") >= 0)
    )

    return valid.withColumn(
        "indicador_preco_outlier",
        F.col("preco") > F.lit(PRICE_OUTLIER_THRESHOLD),
    )


def clean_orders(df: DataFrame, valid_clients: DataFrame, as_of_date: str) -> DataFrame:
    """Valida pedidos e garante que o cliente exista na Silver."""
    cleaned = (
        df
        .withColumn("id_pedido", _try_cast("id_pedido", "BIGINT"))
        .withColumn("id_cliente", _try_cast("id_cliente", "BIGINT"))
        .withColumn("data_pedido", _try_cast("data_pedido", "DATE"))
        .withColumn("status", F.initcap(F.trim(F.col("status"))))
        .withColumn("total", _try_cast("total", "DECIMAL(12,2)"))
        .withColumn("forma_pgto", F.trim(F.col("forma_pgto")))
    )

    valid = cleaned.filter(
        F.col("id_pedido").isNotNull()
        & F.col("data_pedido").isNotNull()
        & (F.col("data_pedido") <= F.lit(as_of_date).cast("date"))
        & F.col("status").isin(VALID_ORDER_STATUSES)
        & F.col("total").isNotNull()
        & (F.col("total") >= 0)
        & F.col("forma_pgto").isNotNull()
        & (F.length("forma_pgto") > 0)
    )

    return valid.join(
        valid_clients.select("id_cliente").dropDuplicates(),
        on="id_cliente",
        how="inner",
    )


def clean_order_items(
    df: DataFrame,
    valid_orders: DataFrame,
    valid_products: DataFrame,
) -> DataFrame:
    """Valida itens, preserva subtotal de origem e calcula subtotal canônico."""
    cleaned = (
        df
        .withColumn("id_item", _try_cast("id_item", "BIGINT"))
        .withColumn("id_pedido", _try_cast("id_pedido", "BIGINT"))
        .withColumn("id_produto", _try_cast("id_produto", "BIGINT"))
        .withColumn("quantidade", _try_cast("quantidade", "INT"))
        .withColumn("preco_unit", _try_cast("preco_unit", "DECIMAL(12,2)"))
        .withColumn("subtotal_origem", _try_cast("subtotal", "DECIMAL(12,2)"))
    )

    valid = cleaned.filter(
        F.col("id_item").isNotNull()
        & F.col("quantidade").isNotNull()
        & (F.col("quantidade") > 0)
        & F.col("preco_unit").isNotNull()
        & (F.col("preco_unit") > 0)
    )

    valid = valid.join(
        valid_orders.select("id_pedido").dropDuplicates(),
        on="id_pedido",
        how="inner",
    ).join(
        valid_products.select("id_produto").dropDuplicates(),
        on="id_produto",
        how="inner",
    )

    calculated = F.round(
        F.col("quantidade") * F.col("preco_unit"), 2
    ).cast("decimal(12,2)")

    return (
        valid
        .withColumn("subtotal_calculado", calculated)
        .withColumn(
            "subtotal_divergente",
            F.col("subtotal_origem").isNull()
            | (F.abs(F.col("subtotal_origem") - F.col("subtotal_calculado")) > F.lit(0.01)),
        )
        .withColumn("subtotal", F.col("subtotal_calculado"))
    )


def build_gold(
    silver_orders: DataFrame,
    silver_clients: DataFrame,
    silver_items: DataFrame,
    silver_products: DataFrame,
) -> DataFrame:
    """Monta fato de vendas; pedidos cancelados não compõem faturamento."""
    orders = silver_orders.filter(F.col("status") != "Cancelado").alias("p")
    clients = silver_clients.alias("c")
    items = silver_items.alias("i")
    products = silver_products.alias("pr")

    return (
        orders
        .join(clients, F.col("p.id_cliente") == F.col("c.id_cliente"), "inner")
        .join(items, F.col("p.id_pedido") == F.col("i.id_pedido"), "inner")
        .join(products, F.col("i.id_produto") == F.col("pr.id_produto"), "inner")
        .select(
            F.col("p.id_pedido"),
            F.col("i.id_item"),
            F.col("p.data_pedido"),
            F.col("c.id_cliente"),
            F.col("c.nome").alias("cliente"),
            F.col("c.estado"),
            F.col("pr.id_produto"),
            F.col("pr.nome").alias("produto"),
            F.col("pr.categoria"),
            F.col("i.quantidade"),
            F.col("i.preco_unit"),
            F.col("i.subtotal").alias("faturamento"),
            F.col("i.subtotal_divergente"),
        )
    )
