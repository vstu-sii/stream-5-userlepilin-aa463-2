FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY plantrace/ plantrace/
COPY service.py .
COPY database/ database/
COPY frontend/prototype/index.html frontend/prototype/index.html
RUN mkdir /journal && chown 65534:65534 /journal
ENV PLANTRACE_DB=/journal/plantrace.sqlite3
USER 65534:65534
ENV HOST=0.0.0.0 PYTHONDONTWRITEBYTECODE=1
CMD ["python", "service.py"]
