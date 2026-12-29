# Versão de terminal (main.py). A interface gráfica precisa de uma área de trabalho.
FROM python:3.15-slim
# O coletor abre o Chrome com janela: o Xvfb faz o papel da tela (e trava sem o tini).
RUN apt-get update \
  && apt-get install -y --no-install-recommends chromium chromium-driver tini xvfb xauth \
  && rm -rf /var/lib/apt/lists/* \
  && echo 'export CHROMIUM_FLAGS="$CHROMIUM_FLAGS --no-sandbox --disable-dev-shm-usage"' > /etc/chromium.d/docker
COPY --from=ghcr.io/astral-sh/uv:0.14 /uv /usr/local/bin/
ENV UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never PYTHONUNBUFFERED=1
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
ENV PATH="/app/.venv/bin:$PATH"
COPY . .
# Os cursos, os cookies e o banco ficam em /dados, para montar uma pasta do computador.
RUN useradd --create-home app && mkdir /dados && chown app /dados
USER app
WORKDIR /dados
ENTRYPOINT ["tini", "--", "xvfb-run", "-a", "python", "/app/main.py"]
