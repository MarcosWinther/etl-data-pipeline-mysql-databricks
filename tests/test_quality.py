"""Testes unitários das asserções de qualidade."""

import pytest

from src.pipeline.quality import (
    assert_no_duplicate_keys,
    assert_no_orphans,
    build_quality_summary,
)

SCHEMA = "id string, valor string"


class TestAssertNoDuplicateKeys:

    def test_unique_keys_pass(self, spark):
        df = spark.createDataFrame([("1", "a"), ("2", "b")], SCHEMA)

        assert_no_duplicate_keys(df, "id", "tabela_teste")

    def test_duplicate_key_raises(self, spark):
        df = spark.createDataFrame([("1", "a"), ("1", "b")], SCHEMA)

        with pytest.raises(AssertionError, match="nula ou duplicada"):
            assert_no_duplicate_keys(df, "id", "tabela_teste")

    def test_null_key_raises(self, spark):
        df = spark.createDataFrame([(None, "a")], SCHEMA)

        with pytest.raises(AssertionError, match="nula ou duplicada"):
            assert_no_duplicate_keys(df, "id", "tabela_teste")


class TestAssertNoOrphans:

    def test_referential_integrity_pass(self, spark):
        child = spark.createDataFrame([("1", "a")], SCHEMA)
        parent = spark.createDataFrame([("1", "pai")], SCHEMA)

        assert_no_orphans(child, parent, "id", "filho -> pai")

    def test_orphan_raises(self, spark):
        child = spark.createDataFrame([("1", "a"), ("999", "orfao")], SCHEMA)
        parent = spark.createDataFrame([("1", "pai")], SCHEMA)

        with pytest.raises(AssertionError, match="registros órfãos"):
            assert_no_orphans(child, parent, "id", "filho -> pai")


class TestBuildQualitySummary:

    def test_summary_counts_accepted_and_rejected(self, spark):
        accepted = spark.createDataFrame(
            [("1", "a"), ("2", "b"), ("3", "c")], SCHEMA
        )

        summary = build_quality_summary(10, accepted, "tabela_teste")

        assert summary == {
            "table": "tabela_teste",
            "source_count": 10,
            "accepted_count": 3,
            "rejected_count": 7,
        }

    def test_accepted_above_source_raises(self, spark):
        accepted = spark.createDataFrame(
            [("1", "a"), ("2", "b")], SCHEMA
        )

        with pytest.raises(ValueError, match="superior"):
            build_quality_summary(1, accepted, "tabela_teste")
