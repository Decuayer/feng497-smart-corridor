# Hardware simulators. Build context: the repository root (docker-compose.yml).
FROM python:3.13-slim
WORKDIR /app/integration
COPY integration/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY shared/contracts /app/shared/contracts
COPY integration/testbench testbench
RUN useradd --system --no-create-home app
USER app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
CMD ["python", "-m", "testbench.fake_esp32"]
