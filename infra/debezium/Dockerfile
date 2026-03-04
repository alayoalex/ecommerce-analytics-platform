# Custom Debezium + Confluent S3 Sink Connector
# ================================================
# The base debezium/connect image is a Kafka Connect instance with CDC
# source plugins. We add the Confluent S3 Sink Connector to enable
# Kafka → MinIO (S3-compatible) data flow.

FROM debezium/connect:2.5

# Install Confluent S3 Sink Connector plugin via confluent-hub
RUN confluent-hub install --no-prompt confluentinc/kafka-connect-s3:10.5.7
