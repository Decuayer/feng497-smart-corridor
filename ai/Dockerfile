# Live bridge and briefing service. Build context: the repository root (docker-compose.yml).
FROM python:3.13-slim
WORKDIR /app
# System libraries that the SUMO wheels load but do not bundle, also without the GUI.
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      libatomic1 libexpat1 libgl1 libx11-6 libxext6 libxrender1 \
 && rm -rf /var/lib/apt/lists/*
COPY ai/requirements.txt ai/
# The bridge needs only these packages; the versions come from requirements.txt.
RUN grep -E '^(eclipse-sumo|traci|sumolib|libsumo|sumo-data|numpy|PyYAML|jsonschema|paho-mqtt)==' \
      ai/requirements.txt > bridge.txt \
 && pip install --no-cache-dir -r bridge.txt
# Only for a trained policy (BRIDGE_POLICY): CPU build of PyTorch, about 1 GB.
ARG WITH_TORCH=false
RUN if [ "$WITH_TORCH" = "true" ]; then \
      pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu \
        "$(grep '^torch==' ai/requirements.txt)" \
      && pip install --no-cache-dir "$(grep '^scipy==' ai/requirements.txt)"; \
    fi
COPY shared/contracts shared/contracts
COPY ai/configs ai/configs
COPY ai/sim_fixtures ai/sim_fixtures
COPY simulation/network simulation/network
COPY simulation/scenarios simulation/scenarios
COPY ai/src ai/src
RUN useradd --system --no-create-home app && mkdir -p ai/runs && chown app ai/runs
USER app
ENV PYTHONPATH=/app/ai/src PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
CMD ["python", "-m", "corridor_ai.bridge"]
