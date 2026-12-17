
FROM python:3.11-slim-bookworm

RUN apt-get update && \
    apt-get install -y --no-install-recommends default-jre-headless curl && \
    rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir pyspark==3.5.3 jupyterlab datasets pandas
WORKDIR /home/work
EXPOSE 8888 4040

CMD ["tail", "-f", "/dev/null"]
