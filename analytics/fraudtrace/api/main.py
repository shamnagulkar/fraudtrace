"""Analytics API app. Run with `make run-analytics`, which starts
    uvicorn --factory fraudtrace.api.main:create_app --host 127.0.0.1 --port 8001 --env-file .env

A factory (not a module-level `app`) so tests can pass their own key and database, e.g. an
in-memory benchmark case.
"""
from fastapi import Depends, FastAPI

from fraudtrace import config
from fraudtrace.api import errors
from fraudtrace.api.routes import router
from fraudtrace.api.security import configured_key, require_internal_key
from fraudtrace.tracing import store as store_mod

DESCRIPTION = """Internal analytics service of FraudTrace: transaction lookup, tracing, patterns and
sensitivity. Called only by the Spring Boot backend, with the `X-Internal-Key` header.
Responses never contain ground-truth labels. Patterns are leads, not proof."""


def create_app(con=None, internal_key: str = None, db_path=None) -> FastAPI:
    """con: an open DuckDB connection (tests); otherwise the read-only database file is opened."""
    if con is None:
        path = db_path or config.DUCKDB_PATH
        if not path.is_file():
            raise RuntimeError(f"{path} not found: run `make data` first.")
        con = store_mod.connect(path)
    app = FastAPI(title="FraudTrace analytics API", version=config.ENGINE_VERSION, description=DESCRIPTION,
                  dependencies=[Depends(require_internal_key)],
                  # No /docs pages: the service is internal; the contract is docs/openapi-analytics.json.
                  docs_url=None, redoc_url=None, openapi_url=None)
    app.state.internal_key = configured_key(internal_key)
    app.state.con = con
    errors.install(app)
    app.include_router(router)
    return app
