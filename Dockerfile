FROM python:3.11-slim
WORKDIR /shop
COPY src /shop/src
ENV PYTHONPATH=/shop/src PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN mkdir -p /data/yard
EXPOSE 8080
CMD ["python", "-m", "spilldesk", "--yard", "/data/yard", "serve", "--host", "0.0.0.0", "--port", "8080"]
