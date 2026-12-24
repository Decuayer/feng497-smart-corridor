# Shortcuts for the presentation demo (docs/runbook.md). Simulation only.
#
#   make demo               preflight, demo data, build and start (presentation mode)
#   make demo-check         is everything up and reporting?
#   make demo-stop          stop and remove the stack (docker compose down -v)
#   make demo-data          regenerate the replay and green-wave data
#   make demo-live-camera   Tekel camera live into the running demo (weekdays 09:00-17:00 only)
#   make checkpoints        train the demo's DQN, IPPO and MARL v2 policies (seed 0) on izmir_twin_v2
#   make presentation       figures, one-page summary, scripts -> presentation/
#   make evidence           deck, report chapter, videos, real-data figures, EVIDENCE.md
#
# PYTHON: an environment with ai/requirements.txt (and SUMO) for the targets that run the AI on
# the host; the demo itself needs only Docker.
PYTHON ?= python3
SUMO_HOME ?= $(shell $(PYTHON) -c 'import sumo; print(sumo.SUMO_HOME)' 2>/dev/null)
export SUMO_HOME

.PHONY: demo demo-check demo-stop demo-data demo-live-camera checkpoints presentation evidence

demo:
	@bash scripts/demo.sh up

demo-check:
	@bash scripts/demo.sh check

demo-stop:
	@bash scripts/demo.sh stop

demo-data:
	@bash scripts/demo.sh data --force

demo-live-camera:
	@bash scripts/demo.sh live-camera

# ASSUMPTION: seed 0 is the demo policy (AI_CHECKPOINT_* in .env.example); the evaluation in
# results v2.0 uses seeds 0-2. About 90 min each on a laptop CPU.
checkpoints:
	PYTHONPATH=ai/src $(PYTHON) -m corridor_ai.marl.train --config ai/configs/marl_v2_queue.yaml \
	  --seed 0 --run-name v2_seed0
	PYTHONPATH=ai/src $(PYTHON) -m corridor_ai.marl.train --config ai/configs/marl_v2_ippo.yaml \
	  --seed 0 --run-name v2_seed0
	PYTHONPATH=ai/src $(PYTHON) -m corridor_ai.marl.train --config ai/configs/marl_v2_hold20.yaml \
	  --seed 0 --run-name v2_seed0

presentation:
	@bash scripts/presentation.sh

evidence:
	@PYTHON="$(PYTHON)" bash scripts/evidence.sh
