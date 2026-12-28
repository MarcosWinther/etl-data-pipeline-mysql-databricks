"""Fixtures compartilhadas da suíte de testes do pipeline."""

import sys
from pathlib import Path

import pytest
from pyspark.sql import SparkSession

PROJECT_ROOT = str(Path(__file__).resolve().parents[1])

if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)


@pytest.fixture(scope="session")
def spark():
    """SparkSession reutilizada por toda a suíte."""
    return SparkSession.builder.appName("pipeline-tests").getOrCreate()
