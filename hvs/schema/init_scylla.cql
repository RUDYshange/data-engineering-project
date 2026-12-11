-- High-Velocity Store (HVS) ScyllaDB Schema — Member 2 (Day 2 Contract)
-- Primary key layout: ((msisdn), start_time, category, usage_type)
-- Supports single-partition O(1) range scans by subscriber (msisdn) and window (start_time).

CREATE KEYSPACE IF NOT EXISTS wtc_hvs
WITH replication = {
    'class': 'NetworkTopologyStrategy',
    'datacenter1': 1
}
AND durable_writes = true;

CREATE TABLE IF NOT EXISTS wtc_hvs.subscriber_usage (
    msisdn text,
    start_time timestamp,
    category text,
    usage_type text,
    total double,
    measure text,
    raw_total bigint,
    raw_measure text,
    zar_total double,
    wak_total double,
    updated_at timestamp,
    PRIMARY KEY ((msisdn), start_time, category, usage_type)
) WITH CLUSTERING ORDER BY (start_time DESC, category ASC, usage_type ASC)
  AND gc_grace_seconds = 86400
  AND compaction = {
      'class': 'SizeTieredCompactionStrategy'
  };
