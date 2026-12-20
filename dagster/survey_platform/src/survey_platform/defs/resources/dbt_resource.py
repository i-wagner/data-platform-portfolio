import os
from pathlib import Path

from dagster_dbt import DbtProject

# Must match transform/defs.yaml, which points the component at the same project.
DBT_PROJECT_DIR = Path(
    os.environ.get("DBT_PROJECT_DIR", Path(__file__).parents[6] / "dbt")
)

DBT_PROJECT = DbtProject(
    project_dir=DBT_PROJECT_DIR,
    profiles_dir=DBT_PROJECT_DIR / "profiles",
)
