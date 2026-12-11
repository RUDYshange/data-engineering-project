#!/usr/bin/env bash
set -euo pipefail

REDPANDA_SERVICE="${REDPANDA_SERVICE:-redpanda-0}"
REPLICATION_FACTOR="${REDPANDA_REPLICATION_FACTOR:-3}"
CDR_PARTITIONS="${CDR_TOPIC_PARTITIONS:-3}"
TICK_PARTITIONS="${TICK_TOPIC_PARTITIONS:-1}"

create_topic_if_missing() {
  local topic="$1"
  local partitions="$2"
  local replicas="$3"

  if docker compose exec -T "$REDPANDA_SERVICE" rpk topic list | awk 'NR>1 {print $1}' | grep -qx "$topic"; then
    echo "Topic '$topic' already exists — skipping."
  else
    echo "Creating topic '$topic' (partitions=$partitions, replicas=$replicas)..."
    docker compose exec -T "$REDPANDA_SERVICE" rpk topic create "$topic" \
      --partitions "$partitions" \
      --replicas "$replicas"
  fi
}

create_topic_if_missing "cdr-data-events" "$CDR_PARTITIONS" "$REPLICATION_FACTOR"
create_topic_if_missing "cdr-voice-events" "$CDR_PARTITIONS" "$REPLICATION_FACTOR"
create_topic_if_missing "tick-data" "$TICK_PARTITIONS" "$REPLICATION_FACTOR"

echo ""
echo "Current Redpanda topics:"
docker compose exec -T "$REDPANDA_SERVICE" rpk topic list
