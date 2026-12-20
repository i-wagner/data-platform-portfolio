import tomllib
from importlib.metadata import version
from pathlib import Path

import yaml
from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from packaging.version import Version

REPO_ROOT = Path(__file__).parents[3]
DBT_PROJECT = REPO_ROOT / "dbt"
DAGSTER_PROJECT = REPO_ROOT / "dagster" / "survey_platform"

PINNED_PACKAGES = ("dbt-core", "dbt-postgres")


def _specifiers(pyproject: Path) -> dict[str, SpecifierSet]:
    deps = tomllib.loads(pyproject.read_text())["project"]["dependencies"]
    reqs = {r.name: r.specifier for r in (Requirement(dep) for dep in deps)}

    return {pkg: reqs[pkg] for pkg in PINNED_PACKAGES}


def _locked_versions(lockfile: Path) -> dict[str, Version]:
    packages = tomllib.loads(lockfile.read_text())["package"]
    locked = {pkg["name"]: Version(pkg["version"]) for pkg in packages}

    return {pkg: locked[pkg] for pkg in PINNED_PACKAGES}


def test_dbt_pins_match_across_projects() -> None:
    assert _specifiers(DBT_PROJECT / "pyproject.toml") == _specifiers(
        DAGSTER_PROJECT / "pyproject.toml"
    )


def test_installed_dbt_satisfies_require_dbt_version() -> None:
    project = yaml.safe_load((DBT_PROJECT / "dbt_project.yml").read_text())
    required = SpecifierSet(",".join(project["require-dbt-version"]))

    assert Version(version("dbt-core")) in required


def test_dbt_lockfiles_resolve_to_same_versions() -> None:
    assert _locked_versions(DBT_PROJECT / "uv.lock") == _locked_versions(
        DAGSTER_PROJECT / "uv.lock"
    )
