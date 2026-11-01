# Reviewed versions: what R-038 has read, and what it has not

The record of the dependency posture (R-038, `docs/rules/dependencies.md`). One row for each time a locked version
came in or was read; the last row of a package is its last reviewed version, and the next update's review reads the
range from that version to the new one (the whole range, so small changes over many releases are read together).
`test/test_supply_chain.py` holds that every package in `requirements.lock` has a row and that its last row is the
locked version.

Columns: **package**, **version**; **how reviewed** (the layers that ran and the reviewer's verdict, or what was not
done); **date** (the day the row was written); **decision** (`grandfathered`, `automatic`, `Ghost: <the question and
the answer>`, `UNSAFE: stopped`); **publisher** (who PyPI's attestations say published the locked wheels, from the
version's integrity answer, or `none` where no wheel carries one; the next update's publisher is compared with it,
`scripts/checks/pypi_facts.py`).

The first rows are the packages locked before R-038: nothing in them was read as a diff, and the publisher is what
PyPI says now about the locked files (2026-11-01). They are not claimed safe, only in use. Add a row for every update,
below the rows of the package before it is changed; never edit a row.

| package | version | how reviewed | date | decision | publisher |
| --- | --- | --- | --- | --- | --- |
| click | 8.5.0 | locked before R-038; not diff-reviewed | 2026-11-01 | grandfathered | GitHub:pallets/click:publish.yaml |
| coverage | 7.16.2 | locked before R-038; not diff-reviewed | 2026-11-01 | grandfathered | GitHub:coveragepy/coveragepy:publish.yml |
| iniconfig | 2.3.1 | locked before R-038; not diff-reviewed | 2026-11-01 | grandfathered | GitHub:pytest-dev/iniconfig:test.yml |
| libcst | 1.9.0 | locked before R-038; not diff-reviewed | 2026-11-01 | grandfathered | GitHub:Instagram/LibCST:pypi_upload.yml |
| lightgbm | 4.7.0 | locked before R-038; not diff-reviewed | 2026-11-01 | grandfathered | none |
| linkify-it-py | 2.2.0 | locked before R-038; not diff-reviewed | 2026-11-01 | grandfathered | GitHub:tsutsu3/linkify-it-py:github-ci.yml |
| markdown-it-py | 4.2.0 | locked before R-038; not diff-reviewed | 2026-11-01 | grandfathered | none |
| mdit-py-plugins | 0.6.1 | locked before R-038; not diff-reviewed | 2026-11-01 | grandfathered | none |
| mdurl | 0.1.2 | locked before R-038; not diff-reviewed | 2026-11-01 | grandfathered | none |
| mutmut | 3.8.0 | locked before R-038; not diff-reviewed | 2026-11-01 | grandfathered | none |
| narwhals | 2.27.1 | locked before R-038; not diff-reviewed | 2026-11-01 | grandfathered | GitHub:narwhals-dev/narwhals:publish_to_pypi.yml |
| numpy | 2.5.4 | locked before R-038; not diff-reviewed | 2026-11-01 | grandfathered | GitHub:numpy/numpy-release:wheels.yml |
| packaging | 26.3 | locked before R-038; not diff-reviewed | 2026-11-01 | grandfathered | GitHub:pypa/packaging:publish.yml |
| platformdirs | 4.13.1 | locked before R-038; not diff-reviewed | 2026-11-01 | grandfathered | GitHub:tox-dev/platformdirs:release.yaml |
| pluggy | 1.7.0 | locked before R-038; not diff-reviewed | 2026-11-01 | grandfathered | GitHub:pytest-dev/pluggy:deploy.yml |
| polars | 2.0.0 | locked before R-038; not diff-reviewed | 2026-11-01 | grandfathered | GitHub:pola-rs/polars:release-python.yml |
| polars-runtime-32 | 2.0.0 | locked before R-038; not diff-reviewed | 2026-11-01 | grandfathered | GitHub:pola-rs/polars:release-python.yml |
| pyarrow | 26.0.0 | locked before R-038; not diff-reviewed | 2026-11-01 | grandfathered | none |
| pygments | 2.21.0 | locked before R-038; not diff-reviewed | 2026-11-01 | grandfathered | none |
| pytest | 9.1.1 | locked before R-038; not diff-reviewed | 2026-11-01 | grandfathered | GitHub:pytest-dev/pytest:deploy.yml |
| pyyaml | 6.0.3 | locked before R-038; not diff-reviewed | 2026-11-01 | grandfathered | none |
| rich | 15.0.0 | locked before R-038; not diff-reviewed | 2026-11-01 | grandfathered | none |
| ruff | 0.17.1 | locked before R-038; not diff-reviewed | 2026-11-01 | grandfathered | none |
| scipy | 1.18.1 | locked before R-038; not diff-reviewed | 2026-11-01 | grandfathered | GitHub:scipy/scipy-release:wheels.yml |
| setproctitle | 1.3.8 | locked before R-038; not diff-reviewed | 2026-11-01 | grandfathered | none |
| textual | 8.2.8 | locked before R-038; not diff-reviewed | 2026-11-01 | grandfathered | none |
| typing-extensions | 4.16.0 | locked before R-038; not diff-reviewed | 2026-11-01 | grandfathered | GitHub:python/typing_extensions:publish.yml |
