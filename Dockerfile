FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY plantrace/ plantrace/
COPY service.py .
USER 65534:65534
ENV HOST=0.0.0.0 PYTHONDONTWRITEBYTECODE=1
CMD ["python", "service.py"]
