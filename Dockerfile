FROM python:3.12-slim

WORKDIR /app

# CLI de Docker estático (Alpine) — funciona con el socket-proxy y no arrastra runc/containerd
COPY --from=docker:28-cli /usr/local/bin/docker /usr/local/bin/docker

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .
COPY agent.py .
COPY static/ ./static/

RUN mkdir -p /app/logs /app/data

EXPOSE 3010

COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

ENTRYPOINT ["/entrypoint.sh"]
