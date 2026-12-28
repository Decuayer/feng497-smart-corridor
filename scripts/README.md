# scripts/: repo-wide helper scripts

Module-specific scripts belong in `<module>/scripts/`. This folder is only for tools that apply to the whole repository.

| Script | Purpose | Usage |
|---|---|---|
| `init_env.py` | Creates or completes the local `.env` with random secrets; never changes values that are set | `python scripts/init_env.py` |
| `validate_contracts.py` | Validates `shared/contracts/`: schemas, examples, registry | `pip install -r scripts/requirements-contracts.txt && python scripts/validate_contracts.py` |
| `generate_contract_models.py` | Generates the Pydantic models, the backend registry and the TypeScript types from `shared/contracts/` | `python scripts/generate_contract_models.py [--check]` |
| `check_large_files.sh` | Fails if a tracked file exceeds 2 MB (gzipped SUMO nets exempt) | `scripts/check_large_files.sh [limit_bytes]` |

All except `init_env.py` run in CI.
