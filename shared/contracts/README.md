# shared/contracts

Cross-team interface definitions. **Everything here is DRAFT (v0.2.0)** until the producer and consumer owners have both approved it in a PR.

| File | Purpose | Owner |
|---|---|---|
| [`intersections.yaml`](intersections.yaml) | The 24 lights: stable ids, class (`pilot`, `corridor`, `network`), actuation (`hil`, `sim_only`), location, SUMO TLS ids | Öykü |
| [`registry/phase_plans.json`](registry/phase_plans.json) | Green phases `P1`...`Pn` per light (generated) | Öykü + Tolga |
| [`registry/lane_map.json`](registry/lane_map.json) | Camera lane id → SUMO lane id (generated) | Nihat + Öykü |
| [`mqtt_topics.md`](mqtt_topics.md) | Topic tree, QoS, retained messages, rules, changes since v0.1 | Ario |
| [`schemas/v0.2/`](schemas/v0.2/) | Envelope and message schemas used on MQTT | see `mqtt_topics.md` |
| [`schemas/`](schemas/) (`*.schema.json`) | v0.1 schemas without envelope: only for the AI's offline files | Demir |

The schemas use JSON Schema draft 2020-12. Each `examples/` folder holds one valid example per message.

## Rules

- Any module may **propose** a change, but the PR needs approval from every owner the change affects (see `.github/CODEOWNERS`).
- `schema_version` follows semantic versioning. Before 1.0.0, a breaking change bumps the minor version and gets a new folder.
- A new light needs an entry in `intersections.yaml`, then run the two scripts below.
- Never edit generated files (`registry/*.json`, `backend/app/contracts/`, `dashboard/src/lib/contracts.ts`) by hand.

## Validate and generate

```bash
pip install -r scripts/requirements-contracts.txt
python scripts/validate_contracts.py              # schemas, examples, registry
python ai/scripts/export_contract_registry.py     # only after a change of the network or the ids (needs the ai environment)
python scripts/generate_contract_models.py        # Pydantic + TypeScript (needs Node.js)
```

CI runs the first script, and the last one with `--check`.

A human-readable summary is in [`docs/interfaces.md`](../../docs/interfaces.md).
