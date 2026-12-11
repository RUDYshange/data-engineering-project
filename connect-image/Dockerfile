FROM quay.io/debezium/connect:2.7.3.Final

RUN mkdir -p /kafka/connect-postgres-only && \
    ln -s /kafka/connect/debezium-connector-postgres \
    /kafka/connect-postgres-only/debezium-connector-postgres

ENV CONNECT_PLUGIN_PATH=/kafka/connect-postgres-only
