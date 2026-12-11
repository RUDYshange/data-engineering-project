# PostgreSQL CDC with Debezium

## 1. Purpose

Debezium captures changes made to the CRM tables in PostgreSQL and
publishes change events to Redpanda through Kafka Connect.

Source database: `wtc_prod`

Source schema: `crm_system`

Captured tables:

- `accounts`
- `addresses`
- `devices`

## 2. Architecture

PostgreSQL WAL
    |
    v
Debezium PostgreSQL Connector
    |
    v
Kafka Connect REST API
    |
    v
Redpanda
    |
    v
CDC consumers and downstream processing

The connector uses PostgreSQL logical decoding through the `pgoutput`
plugin.

## 3. PostgreSQL prerequisites

PostgreSQL must have logical replication enabled.

Check the running configuration:

```sql
SHOW wal_level;
```

Expected result:

`logical`

The connector uses a dedicated PostgreSQL replication user:

- Username: `debezium`
- Database: `wtc_prod`
- Schema: `crm_system`

The Debezium user requires login, replication privileges,
database connection access, schema usage and SELECT privileges
on all captured tables.

The publication must exist before connector registration:

`dbz_publication`

It covers:

- `crm_system.accounts`
- `crm_system.addresses`
- `crm_system.devices`

Verify the publication with:

```sql
SELECT pubname, schemaname, tablename
FROM pg_publication_tables
WHERE pubname = 'dbz_publication'
ORDER BY tablename;
```

## 4. Environment configuration

Credentials must come from the local `.env` file.

Required:

```dotenv
DEBEZIUM_PASSWORD=your_local_debezium_password
```

Optional connection settings:

```dotenv
KAFKA_CONNECT_URL=http://localhost:18083
DEBEZIUM_DB_HOST=postgres
DEBEZIUM_DB_PORT=5432
DEBEZIUM_DB_USER=debezium
DEBEZIUM_DB_NAME=wtc_prod
DEBEZIUM_TOPIC_PREFIX=wtc_prod_crm
```

Never commit `.env` or real passwords.

The `.env.example` file should contain placeholders only.

## 5. Kafka Connect and Debezium

The existing `connect` service is defined in `docker-compose.yml`.

It uses the custom image built from:

`connect-image/Dockerfile`

The image restricts plugin discovery to the PostgreSQL Debezium connector.

The Kafka Connect REST API is exposed at:

`http://localhost:18083`

Check whether the REST API is available:

```powershell
curl.exe -i http://localhost:18083/
```

Check installed connector plugins:

```powershell
Invoke-RestMethod -Uri "http://localhost:18083/connector-plugins"
```

The PostgreSQL plugin should include:

`io.debezium.connector.postgresql.PostgresConnector`

## 6. Connector registration

Run the repeatable registration script from the project root:

```powershell
python -m scripts.register_debezium_connector
```

The script:

1. Loads credentials from `.env`.
2. Checks whether `crm-postgres-connector` exists.
3. Uses `POST /connectors` when it does not exist.
4. Uses `PUT /connectors/crm-postgres-connector/config`
   when it already exists.
5. Writes JSON-formatted logs.

The registration script does not create PostgreSQL tables,
roles or publications. Those are PostgreSQL prerequisites.

## 7. Connector configuration

The connector uses:

| Setting | Value |
|---|---|
| Connector | PostgreSQL Debezium |
| Plugin | `pgoutput` |
| Database | `wtc_prod` |
| Schema | `crm_system` |
| Publication | `dbz_publication` |
| Slot | `debezium_slot` |
| Topic prefix | `wtc_prod_crm` |
| Snapshot mode | `initial` |

The table include list is:

`crm_system.accounts,crm_system.addresses,crm_system.devices`

## 8. Expected CDC topics

Decision 1 locks the topic prefix to `wtc_prod_crm`.

The expected topics are:

| Source table | Expected Redpanda topic |
|---|---|
| `crm_system.accounts` | `wtc_prod_crm.crm_system.accounts` |
| `crm_system.addresses` | `wtc_prod_crm.crm_system.addresses` |
| `crm_system.devices` | `wtc_prod_crm.crm_system.devices` |

These names are derived from the connector configuration.
They must still be confirmed in Redpanda Console.

## 9. CDC event structure

Debezium PostgreSQL change events use an envelope containing:

- `before`: previous row image, where applicable
- `after`: new row image, where applicable
- `source`: source database metadata
- `op`: operation code
- `ts_ms`: event timestamp

Operation codes:

| Operation | Meaning |
|---|---|
| `c` | Insert |
| `u` | Update |
| `d` | Delete |
| `r` | Snapshot read |

The source metadata includes the source timestamp and database
position information.

For downstream processing, Decision 14 requires preserving
the operation, source timestamp and row image.

A delete event has the previous row image in `before`.
Debezium may subsequently emit a null-payload tombstone.

Downstream tombstone handling is a separate consumer responsibility.

## 10. Verify connector status

List registered connectors:

```powershell
curl.exe -sS http://localhost:18083/connectors
```

Check the CRM connector:

```powershell
Invoke-RestMethod `
  -Uri "http://localhost:18083/connectors/crm-postgres-connector/status" |
  ConvertTo-Json -Depth 8
```

The connector and its task should both report `RUNNING`.

Then verify that events are arriving on all three expected topics
using Redpanda Console.

## 11. Testing and evidence

Unit tests:

```powershell
python -m pytest .\tests\test_debezium_registration.py -v
```

Full automated tests:

```powershell
python -m pytest -v
```

Lint:

```powershell
python -m flake8 scripts/register_debezium_connector.py tests/test_debezium_registration.py
```

Live CDC evidence still required:

- INSERT events for all three tables
- UPDATE events for all three tables
- DELETE events for all three tables
- Actual topic names confirmed in Redpanda Console
- A CDC integration test demonstrating that a database change
  arrives on the corresponding topic

## 12. Current verification status

PostgreSQL prerequisites previously verified:

- `wal_level = logical` was configured.
- Debezium replication role exists.
- Debezium SELECT privileges were granted.
- `dbz_publication` covers all three CRM tables.
- All three CRM tables exist in `wtc_prod`.

The registration script and its mocked unit tests have been
implemented.

Live connector registration, topic inspection and CDC event
verification remain pending while the Redpanda/Kafka Connect
infrastructure is unavailable.

Do not mark live CDC evidence complete until actual events
have been observed in Redpanda.

## 13. Sample CDC event fixtures

Illustrative CDC event examples are available for downstream consumers:

- [INSERT event](samples/cdc/accounts-insert.json)
- [UPDATE event](samples/cdc/accounts-update.json)
- [DELETE event](samples/cdc/accounts-delete.json)

These fixtures use the agreed topic prefix and logical Debezium event
envelope. They are synthetic examples, not captured Redpanda messages.

The actual serialized Kafka message format and topic names must be
confirmed against Redpanda Console once the connector is running.

## 15. Verified CRM source table structures

The following structures were inspected directly in `wtc_prod`.

### accounts

Primary key: `account_id` (integer, NOT NULL)

| Column | Type | Nullable |
|---|---|---|
| account_id | integer | No |
| owner_name | varchar(100) | Yes |
| email | varchar(100) | Yes |
| phone_number | varchar(100) | Yes |
| modified_ts | timestamp without time zone | Yes |

### addresses

Primary key: `account_id` (integer, NOT NULL)

| Column | Type | Nullable |
|---|---|---|
| account_id | integer | No |
| street_address | varchar(100) | Yes |
| city | varchar(100) | Yes |
| state | varchar(100) | Yes |
| postal_code | varchar(100) | Yes |
| country | varchar(100) | Yes |
| modified_ts | timestamp without time zone | Yes |

### devices

Primary key: `device_id` (integer, NOT NULL)

| Column | Type | Nullable |
|---|---|---|
| device_id | integer | No |
| account_id | integer | Yes |
| device_name | varchar(100) | Yes |
| device_type | varchar(100) | Yes |
| device_os | varchar(100) | Yes |
| modified_ts | timestamp without time zone | Yes |

All three tables belong to `crm_system` and are members of
`dbz_publication`.

Per Decision 8, timestamps are stored and interpreted as UTC.
The source columns use `timestamp without time zone`.

The CDC integration test currently covers INSERT events for
accounts and addresses. Devices are included in the connector
configuration and publication, but still require live event
verification.

