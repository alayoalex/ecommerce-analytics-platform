# Airflow + PySpark (for spark-submit as remote driver)
# =====================================================
# The base Airflow image doesn't include Java or Spark.
# We add OpenJDK + PySpark so Airflow can submit jobs
# to the Spark standalone cluster via spark-submit.

FROM apache/airflow:2.8.1-python3.11

USER root

# Install OpenJDK 17 (required by Spark)
RUN apt-get update && \
    apt-get install -y --no-install-recommends openjdk-17-jre-headless && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/*

ENV JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64

USER airflow

# Install PySpark (includes spark-submit binary) + requests for DAG HTTP calls
RUN pip install --no-cache-dir pyspark==3.5.4 requests
