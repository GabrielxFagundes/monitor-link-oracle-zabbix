#!/usr/bin/env python3
"""
publica_nuvem.py
------------------
Parte "nuvem" do pipeline híbrido de monitoramento.

O dashboard (dashboard/index.html) pode ficar hospedado em qualquer lugar com
saída HTTP simples: um bucket de object storage compatível com S3 (AWS S3,
Oracle Cloud Object Storage, MinIO, etc.) servido como site estático, ou um
pequeno serviço web na nuvem. Este script pega o dados.json gerado
localmente por coleta_onprem.py (dentro da rede on-prem) e publica no destino
na nuvem, fechando o ciclo híbrido:

    [Sites on-prem] --Zabbix/SSH--> [coleta_onprem.py] --upload--> [Nuvem: storage + dashboard]

Suporta dois modos de publicação, escolhidos por variável de ambiente
PUBLISH_MODE:

  - "s3"    : sobe o arquivo para um bucket compatível com S3 (boto3).
  - "http"  : faz um POST simples para um endpoint HTTP (ex.: uma function
              serverless que grava o arquivo em um storage gerenciado).

Nenhuma credencial fica hardcoded — tudo vem de variáveis de ambiente.
"""
import logging
import os
import sys

import requests

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("publica_nuvem")

LOCAL_FILE = os.environ.get("LOCAL_DADOS_JSON", "dashboard/dados.json")
PUBLISH_MODE = os.environ.get("PUBLISH_MODE", "s3")


def publish_s3():
    import boto3  # importado aqui para o modo "http" não exigir boto3 instalado

    bucket = os.environ["CLOUD_BUCKET"]
    key = os.environ.get("CLOUD_OBJECT_KEY", "monitorlinkoracle/dados.json")
    endpoint_url = os.environ.get("CLOUD_ENDPOINT_URL")  # ex.: endpoint de object storage compatível com S3

    session = boto3.session.Session()
    s3 = session.client(
        "s3",
        endpoint_url=endpoint_url,
        aws_access_key_id=os.environ["CLOUD_ACCESS_KEY"],
        aws_secret_access_key=os.environ["CLOUD_SECRET_KEY"],
    )

    s3.upload_file(
        LOCAL_FILE,
        bucket,
        key,
        ExtraArgs={"ContentType": "application/json", "ACL": "public-read"},
    )
    log.info("Publicado em s3://%s/%s (endpoint=%s)", bucket, key, endpoint_url or "aws")


def publish_http():
    url = os.environ["CLOUD_WEBHOOK_URL"]
    token = os.environ.get("CLOUD_WEBHOOK_TOKEN")

    with open(LOCAL_FILE, "rb") as f:
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        resp = requests.post(url, data=f, headers=headers, timeout=15)
        resp.raise_for_status()
    log.info("Publicado via HTTP em %s (status %s)", url, resp.status_code)


def main():
    if not os.path.exists(LOCAL_FILE):
        log.error("Arquivo %s não encontrado. Rode coleta_onprem.py antes.", LOCAL_FILE)
        sys.exit(1)

    if PUBLISH_MODE == "s3":
        publish_s3()
    elif PUBLISH_MODE == "http":
        publish_http()
    else:
        log.error("PUBLISH_MODE inválido: %s (use 's3' ou 'http')", PUBLISH_MODE)
        sys.exit(1)


if __name__ == "__main__":
    main()
