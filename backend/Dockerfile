# API TraçaBénin (Python 3.11, FastAPI)
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_PROJECT_ENVIRONMENT=/opt/venv PATH="/opt/venv/bin:$PATH" PYTHONPATH=/app
RUN pip install --no-cache-dir uv
WORKDIR /app

# Dépendances d'abord (cache Docker), code ensuite
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project
COPY . .

EXPOSE 8000
CMD ["sh", "./demarrer.sh"]
