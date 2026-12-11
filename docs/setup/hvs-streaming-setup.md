# Streaming and High-Velocity Store (HVS)

## Day 1: Environment Setup, Configuration, and Verification

**Member 2 (M2) Deliverables | Milestone: Gate 1 (Day 5)**

---

## 1. Overview of Member 2 Scope

Member 2 is responsible for the **Streaming and High-Velocity Store (HVS)** components of the telecommunications analytics architecture:
1. **Redpanda 3-Node Cluster**: Distributed, Raft-replicated streaming platform with Kafka API compatibility for zero data loss ingestion and delivery (SFTP CDR data, CRM CDC events, and Forex market ticks).
2. **Redpanda Console**: Web UI and observability dashboard providing cluster health, broker monitoring, topic management, schema registry inspection, and message tracing.
3. **ScyllaDB High-Velocity Store**: Ultra-low-latency NoSQL database serving as the high-velocity sink for aggregated subscriber usage totals, enabling single-partition $O(1)$ reads by `msisdn` within a 60-second SLA.

---

## 2. Redpanda 3-Node Cluster Setup & Verification

The Redpanda cluster runs three independent broker nodes configured with Raft consensus (`redpanda-0`, `redpanda-1`, and `redpanda-2`).

### 2.1 Start the Streaming Infrastructure

From the project root directory, run:

```bash
docker compose up -d redpanda-0 redpanda-1 redpanda-2 console scylladb
```

### 2.2 Verify Container Status

Check that all containers are up and healthy:

```bash
docker compose ps
```

**Expected output:**
```text
NAME               STATUS          PORTS
redpanda-0         Up (healthy)    18081/tcp, 18082/tcp, 19092/tcp, 19644/tcp
redpanda-1         Up (healthy)    28081/tcp, 28082/tcp, 29092/tcp, 29644/tcp
redpanda-2         Up (healthy)    38081/tcp, 38082/tcp, 39092/tcp, 39644/tcp
redpanda-console   Up              18084:8080/tcp
scylladb           Up (healthy)    9042:9042/tcp
```

### 2.3 Verify Cluster Health via `rpk`

Execute `rpk cluster health` inside `redpanda-0`:

```bash
docker compose exec redpanda-0 rpk cluster health
```

**Expected output:**
```text
CLUSTER HEALTH OVERVIEW
=======================
Healthy:                          true
Unhealthy reasons:                []
Controller ID:                    0
All nodes:                        [0 1 2]
Nodes down:                       []
Leaderless partitions (0):        []
Under-replicated partitions (0):  []
```

- **Healthy: true** confirms that the cluster has reached quorum.
- **All nodes: [0 1 2]** confirms that all three brokers have joined the Raft group.
- **Nodes down: []** confirms no partition splits or unresponsive brokers.

### 2.4 Verify Active Brokers and Cluster Topology

Execute `rpk cluster info` to inspect the registered brokers:

```bash
docker compose exec redpanda-0 rpk cluster info
```

**Expected output:**
```text
CLUSTER
=======
redpanda.<cluster-uuid>

BROKERS
=======
ID    HOST        PORT
0*    redpanda-0  9092
1     redpanda-1  9092
2     redpanda-2  9092

TOPICS
======
NAME      PARTITIONS  REPLICAS
_schemas  1           3
```

---

## 3. Redpanda Console Verification

Redpanda Console provides the primary operational interface for monitoring cluster topology, broker load, consumer lag, and topic messages.

### 3.1 Web UI Access

Open your web browser and navigate to:
```text
http://localhost:18084
```

### 3.2 High-Availability Console Configuration

In `docker-compose.yml`, Redpanda Console is configured to connect to all three brokers and admin APIs, ensuring continuous console operation even during single-node restarts:

```yaml
  console:
    container_name: redpanda-console
    image: docker.redpanda.com/redpandadata/console:v2.7.2
    networks:
      - wtc_cap_one
    entrypoint: /bin/sh
    command: -c 'echo "$$CONSOLE_CONFIG_FILE" > /tmp/config.yml; /app/console'
    environment:
      CONFIG_FILEPATH: /tmp/config.yml
      CONSOLE_CONFIG_FILE: |
        kafka:
          brokers: ["redpanda-0:9092", "redpanda-1:9092", "redpanda-2:9092"]
          schemaRegistry:
            enabled: true
            urls: ["http://redpanda-0:8081", "http://redpanda-1:8081", "http://redpanda-2:8081"]
        redpanda:
          adminApi:
            enabled: true
            urls: ["http://redpanda-0:9644", "http://redpanda-1:9644", "http://redpanda-2:9644"]
    ports:
      - 18084:8080
    depends_on:
      redpanda-0:
        condition: service_healthy
      redpanda-1:
        condition: service_healthy
      redpanda-2:
        condition: service_healthy
```

### 3.3 Verify Console HTTP and REST API via CLI

Check HTTP status:
```bash
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:18084
```
**Expected:** `200`

Inspect cluster metadata via the Console API:
```bash
curl -s http://localhost:18084/api/cluster | jq .clusterInfo
```
**Expected:** `brokers` list contains all 3 brokers (IDs 0, 1, 2) with status healthy.

---

## 4. ScyllaDB High-Velocity Store Setup & Resource Capping

### 4.1 Risk 2 Mitigation: Docker Resource Constraints

In accordance with **Risk 2 from the Merged Execution Plan** (*"Docker cannot run everything: check resources on Day 1; cap ScyllaDB memory and CPU in compose"*):
- ScyllaDB is powered by the Seastar asynchronous C++ engine, which by default attempts to claim all available host CPU cores and memory.
- In `docker-compose.yml`, ScyllaDB is strictly capped to:
  * `--smp 1`: Exactly 1 CPU thread.
  * `--memory 400M`: Internal memory pool capped to 400 MB (preventing OOM errors across development environments).
  * `--overprovisioned 1`: Informs Seastar of virtualized scheduling so it avoids CPU busy-polling.
  * `--developer-mode 1`: Bypasses kernel production tuning and storage benchmarking checks.
  * Docker cgroup limits: `cpus: "1.0"`, `memory: "1g"`, reservations: `cpus: "0.5"`, `memory: "256m"`.

```yaml
  # Member 2: High-Velocity Store (HVS)
  scylladb:
    image: scylladb/scylla:5.4
    container_name: scylladb
    command: --smp 1 --memory 400M --overprovisioned 1 --developer-mode 1
    networks:
      - wtc_cap_one
    ports:
      - "9042:9042"
    volumes:
      - scylladb:/var/lib/scylla
    healthcheck:
      test: ["CMD-SHELL", "cqlsh -e 'DESCRIBE KEYSPACES;' || exit 1"]
      interval: 10s
      timeout: 10s
      retries: 30
      start_period: 30s
    deploy:
      resources:
        limits:
          cpus: "1.0"
          memory: "1g"
        reservations:
          cpus: "0.5"
          memory: "256m"
```

---

## 5. ScyllaDB Verification via `nodetool` and `cqlsh`

### 5.1 Check Cluster Status with `nodetool`

Run `nodetool status` inside the container:

```bash
docker compose exec scylladb nodetool status
```

**Expected output:**
```text
Datacenter: datacenter1
=======================
Status=Up/Down
|/ State=Normal/Leaving/Joining/Moving
--  Address    Load       Tokens  Owns  Host ID                               Rack
UN  10.89.0.7  100.26 KB  256     ?     5ac55d24-38f0-4cd8-b3e2-5612b26d1cfd  rack1
```
- **Status=UN (Up Normal)** confirms the node is healthy and serving requests.

### 5.2 Test CQL Connectivity

Run `cqlsh` to list existing system keyspaces:

```bash
docker compose exec scylladb cqlsh -e "DESCRIBE KEYSPACES;"
```

**Expected output:**
```text
system_auth  system_distributed  system_traces  system_schema  system  system_distributed_everywhere
```

### 5.3 Verify Read, Write, and Schema Creation Permissions

Test DDL and DML operations using an isolated test keyspace:

```bash
docker compose exec scylladb cqlsh -e "
CREATE KEYSPACE IF NOT EXISTS test_m2_verify
WITH replication = {'class': 'SimpleStrategy', 'replication_factor': 1};

CREATE TABLE IF NOT EXISTS test_m2_verify.subscriber_usage (
    msisdn text,
    start_time timestamp,
    category text,
    usage_type text,
    total double,
    PRIMARY KEY ((msisdn), start_time, category, usage_type)
);

INSERT INTO test_m2_verify.subscriber_usage (msisdn, start_time, category, usage_type, total)
VALUES ('27820000001', '2026-11-23 20:00:00', 'Voice', 'call_duration', 120.0);

SELECT * FROM test_m2_verify.subscriber_usage WHERE msisdn = '27820000001';

DROP KEYSPACE test_m2_verify;
"
```

**Expected output:**
```text
 msisdn      | start_time                      | category | usage_type    | total
-------------+---------------------------------+----------+---------------+-------
 27820000001 | 2026-11-23 20:00:00.000000+0000 |    Voice | call_duration |   120
(1 rows)
```

---

## 6. Python Client Connectivity (`cassandra-driver`)

Downstream services (the Stream Worker `D3` and the REST API `D5`) connect to ScyllaDB using `cassandra-driver`. Teammates can verify Python connectivity using:

```python
from cassandra.cluster import Cluster

# Connect to ScyllaDB native transport
cluster = Cluster(["localhost"], port=9042)
session = cluster.connect()

rows = session.execute("SELECT cluster_name, release_version FROM system.local")
for row in rows:
    print(f"Connected to ScyllaDB: {row.cluster_name} (version {row.release_version})")

cluster.shutdown()
```

---

## 7. Published Ports Reference for Member 2 Services

| Service | Internal Port | Host Port | Protocol | Purpose |
|---|---|---|---|---|
| `redpanda-0` | 9092 | 19092 | Kafka API | Kafka broker 0 client API |
| `redpanda-0` | 8081 | 18081 | HTTP | Schema Registry node 0 |
| `redpanda-0` | 8082 | 18082 | HTTP | PandaProxy node 0 |
| `redpanda-0` | 9644 | 19644 | HTTP | Admin API node 0 |
| `redpanda-1` | 9092 | 29092 | Kafka API | Kafka broker 1 client API |
| `redpanda-1` | 8081 | 28081 | HTTP | Schema Registry node 1 |
| `redpanda-1` | 8082 | 28082 | HTTP | PandaProxy node 1 |
| `redpanda-1` | 9644 | 29644 | HTTP | Admin API node 1 |
| `redpanda-2` | 9092 | 39092 | Kafka API | Kafka broker 2 client API |
| `redpanda-2` | 8081 | 38081 | HTTP | Schema Registry node 2 |
| `redpanda-2` | 8082 | 38082 | HTTP | PandaProxy node 2 |
| `redpanda-2` | 9644 | 39644 | HTTP | Admin API node 2 |
| `console` | 8080 | 18084 | HTTP | Redpanda Console Web UI |
| `scylladb` | 9042 | 9042 | CQL Native | ScyllaDB native transport protocol |

---

## 8. Automated Verification Script

An automated verification test script is provided in `scripts/verify_m2_setup.py`.

Run it from the project root:

```bash
python scripts/verify_m2_setup.py
```

**Expected output:**
```text
============================================================
  WTC CAPSTONE | Day 1 Verification - Member 2 (Streaming & HVS)
============================================================

[1/4] Checking Redpanda 3-Node Cluster Health...
  PASS: All 3 nodes [0, 1, 2] present and healthy.

[2/4] Checking Redpanda Console...
  PASS: Redpanda Console reachable at http://localhost:18084 with all 3 brokers healthy.

[3/4] Checking ScyllaDB Health & CQL Connectivity...
  PASS: ScyllaDB node status is Up Normal (UN).
  PASS: ScyllaDB CQL native transport on port 9042 is accepting queries.

[4/4] Verifying Resource Caps (Risk 2: Docker cannot run everything)...
  PASS: ScyllaDB Seastar CPU, memory, overprovisioned and developer mode flags active.

============================================================
  ALL MEMBER 2 DELIVERABLES VERIFIED SUCCESSFULLY (4/4 PASSED)
============================================================
```

### 8.1 Day 2 Schema Init, Dependencies, and Seeding

Install Member 2 Python dependencies (includes `pyasyncore` so `cassandra-driver` runs cleanly on Python 3.12+):

```bash
pip install -r hvs/requirements.txt
```

Apply the Day 2 Redpanda topics and ScyllaDB schema, then seed and verify deterministic sample rows:

```bash
bash hvs/topics/create_topics.sh
python -m hvs.schema.seed_scylla --verify
```

`seed_scylla.py` idempotently applies `hvs/schema/init_scylla.cql`, upserts deterministic sample rows for MSISDN `2712345678`, and (with `--verify`) runs a `cassandra-driver` prepared-statement range query on `wtc_hvs.subscriber_usage`.

*(Note: `scripts/verify_m2_setup.py` auto-detects `docker` or WSL `podman`.)*

---

## 9. Troubleshooting and Diagnostic Commands

### View Redpanda Cluster Logs
```bash
docker compose logs redpanda-0 --tail 50
docker compose logs redpanda-1 --tail 50
docker compose logs redpanda-2 --tail 50
```

### View Redpanda Console Logs
```bash
docker compose logs console --tail 50
```

### View ScyllaDB Logs
```bash
docker compose logs scylladb --tail 50
```

### Check Cgroup Resource Usage
```bash
docker stats --no-stream
```

---

## 10. Day 1 Completion Checklist (Member 2)

- [x] Redpanda 3-node cluster running in `docker-compose.yml`.
- [x] All 3 Redpanda brokers healthy (`rpk cluster health` shows `Healthy: true`, nodes `[0 1 2]`).
- [x] Redpanda Console running and reachable at `http://localhost:18084`.
- [x] Redpanda Console displays all 3 brokers healthy.
- [x] ScyllaDB service defined and running in `docker-compose.yml`.
- [x] Memory and CPU capped in compose via deploy limits and Seastar `--smp 1 --memory 400M` flags (Risk 2 mitigated).
- [x] ScyllaDB cluster status verified as `UN` via `nodetool status`.
- [x] ScyllaDB CQL native transport accepting queries on port `9042` via `cqlsh`.
- [x] Test keyspace creation, table schema creation, insert, and select verified.
- [x] Automated verification script `scripts/verify_m2_setup.py` created and passing (4/4 checks).
- [x] Documented in `docs/setup/hvs-streaming-setup.md` so teammates can reproduce from clean checkout.
- [x] No secrets in code; credentials/configs isolated.
- [x] Feature branch `M2-Day1-Set-up` created, committed frequently, and pushed to remote repo.
- [x] Local standup PDF generated for team sync.

---

## 11. Day 2 Completion Checklist (Member 2)

- [x] ScyllaDB keyspace & table DDL locked in `hvs/schema/init_scylla.cql` (`PRIMARY KEY ((msisdn), start_time, category, usage_type)`) and synced in the local container.
- [x] Redpanda topics provisioned (`hvs/topics/create_topics.sh`: `cdr-data-events` 3p/RF=3, `cdr-voice-events` 3p/RF=3, `tick-data` 1p/RF=3).
- [x] Deterministic mock CDR and Forex producers (`hvs/mocks/mock_cdr_producer.py`, `hvs/mocks/mock_forex_producer.py`) aligned to M1's `data` envelope and naive UTC microsecond timestamps.
- [x] 60 s SLA budget documented (`docs/contracts/m2-hvs-contracts.md`) and billing/FX formulas verified (`hvs/billing.py`, `tests/test_billing_vectors.py`, `tests/test_hvs_mocks.py`).
- [x] Member 2 Python dependencies declared in `hvs/requirements.txt` (including `pyasyncore` for Python 3.12+ `cassandra-driver` compatibility).
- [x] Seeding and prepared-statement range query verified against live ScyllaDB (`python -m hvs.schema.seed_scylla --verify`).

---

## 12. Day 3–5 Completion Checklist (Member 2 — Gate 1)

- [x] **Day 3:** Forex tick consumer (`hvs/consumer/tick_consumer.py`) tracks latest `MRVZAR` and `WAKMRV` mid-prices in memory with JSON batch logging (`tests/test_stream.py`).
- [x] **Day 4:** Stream consumer skeleton (`hvs/consumer/stream_worker.py`) consumes `cdr-data-events`, `cdr-voice-events`, and `tick-data` under group `d3-hvs-stream-worker` with decoupled `consume()`, `aggregate()`, and `flush()` steps and JSON logging.
- [x] **Day 4:** Unit tests extended in `tests/test_stream.py` verifying Day 2 CDR data/voice parsing, deduplication, malformed record skipping, tick updates, and JSON batch logs; `flake8` lint clean across all `hvs/` files and tests.
- [x] **Day 5 (Gate 1):** ScyllaDB `wtc_hvs.subscriber_usage` seeded idempotently for sample MSISDNs (`2712345678`, `27820000001`) and verified via `cassandra-driver` prepared-statement range query (`python -m hvs.schema.seed_scylla --verify`).
