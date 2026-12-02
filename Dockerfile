FROM apache/airflow:3.3.2-python3.12

USER root
RUN apt-get update \
    && apt-get install -y --no-install-recommends chromium chromium-driver \
    && rm -rf /var/lib/apt/lists/*
ENV TCC_CHROME_BIN=/usr/bin/chromium \
    TCC_CHROMEDRIVER=/usr/bin/chromedriver \
    TCC_CHROME_NO_SANDBOX=1

COPY --chown=airflow:0 . /opt/tcc-data
USER airflow
WORKDIR /opt/tcc-data
# fixa o apache-airflow da imagem para o pip nao troca-lo ao resolver as dependencias do pacote
RUN pip install --no-cache-dir "apache-airflow==${AIRFLOW_VERSION}" -e . pytest
