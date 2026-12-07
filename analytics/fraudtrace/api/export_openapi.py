"""Write the API contract to docs/openapi-analytics.json (`make openapi`).
A test checks that the committed file matches the code, so the contract never drifts."""
import json
import sys

import duckdb

from fraudtrace import config
from fraudtrace.api.main import create_app

OUT = config.REPO_ROOT / "docs" / "openapi-analytics.json"


def openapi_text() -> str:
    # The schema does not depend on the data or the key, so an empty in-memory DB and a dummy key do.
    app = create_app(con=duckdb.connect(), internal_key="x" * config.API_KEY_MIN_LENGTH)
    return json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"


def main() -> int:
    OUT.write_text(openapi_text())
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
