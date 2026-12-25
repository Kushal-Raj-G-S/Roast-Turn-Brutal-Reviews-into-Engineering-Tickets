"""Run dbt against the local BigQuery emulator. Usage: python run_dbt.py build

dbt has no setting for a different BigQuery address, so this swaps in a client
that points at the emulator. The models in dbt/roast_dbt are used unchanged.
Needs the dbt environment from dbt/roast_dbt (dbt-core and dbt-bigquery 1.9).
"""
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import dbt.adapters.bigquery.clients as clients
from dbt.cli.main import dbtRunner
from google.auth.credentials import AnonymousCredentials
from google.cloud import bigquery

ADDRESS = "http://" + os.getenv("BIGQUERY_EMULATOR_HOST", "127.0.0.1:9050")
PROJECT_DIR = Path(__file__).resolve().parents[2] / "dbt" / "roast_dbt"
PROFILE = """
roast_dbt:
  target: local
  outputs:
    local: {type: bigquery, method: oauth-secrets, token: local, project: roast-local,
            dataset: roast_warehouse, threads: 1, location: US}
"""


class LocalClient(bigquery.Client):
    def get_table(self, table, *args, **kwargs):
        # The emulator does not say which table a query wrote to. dbt asks only
        # to print a row count, so give it an empty answer.
        if table is None:
            return SimpleNamespace(num_rows=None)
        return super().get_table(table, *args, **kwargs)


def local_client(credentials):
    return LocalClient(
        project=credentials.execution_project,
        credentials=AnonymousCredentials(),
        client_options={"api_endpoint": ADDRESS},
    )


clients._create_bigquery_client = local_client

# The emulator cannot replace a view or run dbt's MERGE, so start from an empty
# set of models each time. They are rebuilt from the tables the pipeline loads.
db = local_client(SimpleNamespace(execution_project="roast-local"))
for model in (PROJECT_DIR / "models").glob("*/*.sql"):
    db.delete_table(f"roast-local.roast_warehouse.{model.stem}", not_found_ok=True)

with tempfile.TemporaryDirectory() as profiles:
    Path(profiles, "profiles.yml").write_text(PROFILE)
    result = dbtRunner().invoke(
        [*sys.argv[1:], "--project-dir", str(PROJECT_DIR), "--profiles-dir", profiles]
    )
sys.exit(0 if result.success else 1)
