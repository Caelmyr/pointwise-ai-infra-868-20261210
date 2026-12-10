FROM python:3.11-slim
WORKDIR /app
COPY src ./src
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1
EXPOSE 18595
CMD ["python3", "-m", "calltrace", "serve", "--state", "/state/workbench.sqlite", "--host", "0.0.0.0", "--port", "18595"]
