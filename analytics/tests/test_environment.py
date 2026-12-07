"""M0 smoke tests: the project venv has the right Python and every pinned library imports."""
import importlib
import platform
import sys

import pytest

import fraudtrace


def test_python_is_311_from_project_venv():
    # CLAUDE.md: Python 3.11 from the project .venv, never from conda.
    assert sys.version_info[:2] == (3, 11)
    assert sys.prefix != sys.base_prefix, "not running inside a virtual environment"
    assert "conda" not in sys.executable.lower()


@pytest.mark.parametrize("module", ["duckdb", "fastapi", "uvicorn", "pydantic", "networkx",
                                    "xgboost", "shap", "sklearn", "numpy", "pandas"])
def test_library_imports(module):
    importlib.import_module(module)


def test_duckdb_runs_a_query_with_memory_cap():
    import duckdb
    con = duckdb.connect()
    con.execute("SET memory_limit='4GB'")  # same cap as the API connection (D19)
    assert con.execute("SELECT 40 + 2").fetchone() == (42,)


def test_package_version():
    assert fraudtrace.__version__ == "0.1.0"


def test_native_arm64_on_apple_silicon():
    if sys.platform == "darwin":
        assert platform.machine() == "arm64"
