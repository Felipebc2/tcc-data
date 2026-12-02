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
# pins the image's apache-airflow so pip does not swap it while resolving the package's dependencies
RUN pip install --no-cache-dir "apache-airflow==${AIRFLOW_VERSION}" -e . pytest
