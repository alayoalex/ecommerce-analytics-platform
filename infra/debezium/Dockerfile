# Custom Debezium + Confluent S3 Sink Connector
# ================================================
# The base debezium/connect image is a Kafka Connect instance with CDC
# source plugins. We add the Confluent S3 Sink Connector to enable
# Kafka → MinIO (S3-compatible) data flow.

FROM debezium/connect:2.5

# Download and install Confluent S3 Sink Connector plugin manually
# (debezium/connect doesn't include confluent-hub CLI)
USER root
RUN mkdir -p /kafka/connect/kafka-connect-s3 && \
    curl -fSL "https://d2p6pa21dvn84.cloudfront.net/api/plugins/confluentinc/kafka-connect-s3/versions/10.5.7/confluentinc-kafka-connect-s3-10.5.7.zip" \
        -o /tmp/kafka-connect-s3.zip && \
    unzip -o /tmp/kafka-connect-s3.zip -d /tmp/kafka-connect-s3 && \
    mv /tmp/kafka-connect-s3/confluentinc-kafka-connect-s3-10.5.7/lib/* /kafka/connect/kafka-connect-s3/ && \
    rm -rf /tmp/kafka-connect-s3 /tmp/kafka-connect-s3.zip
USER kafka
