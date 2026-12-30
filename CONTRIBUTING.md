# Contributing

Use Python 3.11, uv and FFmpeg with libx264. Run these checks from a fresh checkout.

~~~sh
uv sync --locked
uv run --offline --locked ruff check .
uv run --offline --locked ruff format --check .
uv run --offline --locked pytest -q
uv build --wheel
uv run --offline --locked python tools/check_distribution.py dist/*.whl
~~~

Use a fresh output directory with one wheel. On Windows pass its exact path. When adding files, review the staged diff and update `tools/public-files.txt` explicitly. The check compares tracked paths, wheel entries and the packaged source and license bytes. Review file contents, metadata, history and sharing rights separately before publication.

Keep regression examples small, generated, deterministic and offline. Add a failing case before changing a measurement. Document changes to metric semantics with a protocol version and the effect on historical comparisons. Include test results in pull requests.

Do not submit private footage, generated reports, credentials, logs or billing data. For timing issues, include a synthetic reproducer, FFmpeg version, expected timestamps and observed differences. Review [measurement limitations](docs/BENCHMARK.md) before reporting differences as defects.
