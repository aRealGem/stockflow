# Contributing

Thanks for your interest in contributing to Stockflow!

## Development setup
```bash
python3 -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Running tests
```bash
pytest -q
# or
scripts/run_local_tests.sh
```

## Code guidelines
- Keep changes focused and well‑scoped; add or update tests where practical.
- Do not commit secrets or credentials. Use `config_public.example.yaml` as reference; keep `config_master.yaml` local only.
- Large media files and generated artifacts are ignored by `.gitignore`.

## Pull requests
- Base branch: `main`.
- Describe the change, motivation, and any user‑visible impact.
- Ensure CI passes.

## Security
- See `SECURITY.md` for vulnerability reporting.
