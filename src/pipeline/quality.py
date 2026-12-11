
"""Asserções reutilizáveis de qualidade de dados."""

from pyspark.sql import DataFrame
from pyspark.sql import functions as F


def assert_no_duplicate_keys(df: DataFrame, key: str, table_name: str) -> None:
    duplicates = df.groupBy(key).count().filter(
        F.col(key).isNull() | (F.col("count") > 1)
    )
    if duplicates.limit(1).count():
        sample = [row.asDict() for row in duplicates.limit(5).collect()]
        raise AssertionError(
            f"{table_name}: chave {key} nula ou duplicada. Amostra: {sample}"
        )


def assert_no_orphans(
    child: DataFrame, parent: DataFrame, key: str, relationship: str
) -> None:
    orphans = child.join(
        parent.select(key).dropDuplicates(),
        on=key,
        how="left_anti",
    )
    if orphans.limit(1).count():
        sample = [row.asDict() for row in orphans.limit(5).collect()]
        raise AssertionError(
            f"{relationship}: registros órfãos encontrados. Amostra: {sample}"
        )


def assert_non_negative(df: DataFrame, column: str, table_name: str) -> None:
    invalid = df.filter(F.col(column).isNull() | (F.col(column) < 0))
    if invalid.limit(1).count():
        raise AssertionError(f"{table_name}: valores nulos ou negativos em {column}.")


def build_quality_summary(source_count: int, accepted_df: DataFrame,
                          table_name: str) -> dict:
    accepted_count = accepted_df.count()
    return {
        "table": table_name,
        "source_count": source_count,
        "accepted_count": accepted_count,
        "rejected_count": source_count - accepted_count,
    }
