FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76
WORKDIR /app
COPY requirements.lock .
RUN pip install --require-hashes --no-cache-dir -r requirements.lock
COPY plantrace/ plantrace/
COPY service.py .
COPY database/ database/
COPY frontend/prototype/index.html frontend/prototype/index.html
RUN mkdir /journal && chown 65534:65534 /journal
ENV PLANTRACE_DB=/journal/plantrace.sqlite3
USER 65534:65534
ENV HOST=0.0.0.0 PYTHONDONTWRITEBYTECODE=1
CMD ["python", "service.py"]
