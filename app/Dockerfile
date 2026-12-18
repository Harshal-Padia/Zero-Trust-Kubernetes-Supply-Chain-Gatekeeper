# Stage 1: Builder (temporary workshop where packages are installed)
FROM python:3.13-slim AS builder
WORKDIR /install
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# Stage 2: Runtime (clean final shipping box)
FROM python:3.13-slim AS runtime
WORKDIR /app

RUN useradd --create-home --uid 10001 appuser
COPY --from=builder /install /usr/local
COPY main.py .

USER 10001
EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
