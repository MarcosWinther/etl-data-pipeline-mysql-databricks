"""Funções reutilizáveis para validação da qualidade dos dados."""

from pyspark.sql import DataFrame
from pyspark.sql import functions as F


def assert_no_duplicate_keys(
    df: DataFrame,
    key: str,
    table_name: str,
) -> None:
    """Verifica se uma chave possui valores nulos ou duplicados."""

    invalid_keys = (
        df.groupBy(key)
        .count()
        .filter(
            F.col(key).isNull()
            | (F.col("count") > 1)
        )
    )

    if invalid_keys.limit(1).count() > 0:
        sample = [
            row.asDict()
            for row in invalid_keys.limit(5).collect()
        ]

        raise AssertionError(
            f"{table_name}: chave {key} nula ou duplicada. "
            f"Amostra: {sample}"
        )


def assert_no_orphans(
    child: DataFrame,
    parent: DataFrame,
    key: str,
    relationship: str,
) -> None:
    """Verifica a integridade referencial entre duas tabelas."""

    orphans = child.join(
        parent.select(key).dropDuplicates(),
        on=key,
        how="left_anti",
    )

    if orphans.limit(1).count() > 0:
        sample = [
            row.asDict()
            for row in orphans.limit(5).collect()
        ]

        raise AssertionError(
            f"{relationship}: registros órfãos encontrados. "
            f"Amostra: {sample}"
        )


def assert_non_negative(
    df: DataFrame,
    column: str,
    table_name: str,
) -> None:
    """Verifica a existência de valores nulos ou negativos."""

    invalid_values = df.filter(
        F.col(column).isNull()
        | (F.col(column) < 0)
    )

    if invalid_values.limit(1).count() > 0:
        raise AssertionError(
            f"{table_name}: valores nulos ou negativos "
            f"encontrados na coluna {column}."
        )


def build_quality_summary(
    source_count: int,
    accepted_df: DataFrame,
    table_name: str,
) -> dict:
    """Gera um resumo quantitativo da qualidade dos dados."""

    accepted_count = accepted_df.count()

    rejected_count = source_count - accepted_count

    if rejected_count < 0:
        raise ValueError(
            f"{table_name}: quantidade aceita superior "
            "à quantidade de registros de origem."
        )

    return {
        "table": table_name,
        "source_count": source_count,
        "accepted_count": accepted_count,
        "rejected_count": rejected_count,
    }
