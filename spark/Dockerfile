# Custom Spark image with Python 3.11
# ====================================
# The base apache/spark:3.5.4 ships Python 3.8 (Debian-based).
# Our Airflow driver uses Python 3.11. PySpark requires matching
# minor versions between driver and executors.
# We use miniforge (conda-forge) to install Python 3.11 — no TOS required.

FROM apache/spark:3.5.4

USER root

RUN curl -fsSL https://github.com/conda-forge/miniforge/releases/latest/download/Miniforge3-Linux-x86_64.sh \
        -o /tmp/miniforge.sh && \
    bash /tmp/miniforge.sh -b -p /opt/conda && \
    rm /tmp/miniforge.sh && \
    /opt/conda/bin/conda install -y python=3.11 && \
    /opt/conda/bin/conda clean -afy

ENV PYSPARK_PYTHON=/opt/conda/bin/python
ENV PYSPARK_DRIVER_PYTHON=/opt/conda/bin/python

USER spark
