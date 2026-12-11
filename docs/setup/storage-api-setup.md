# API and Storage

## Day 1: Environment Setup and Verification

### 1. Check the Docker Compose Environment

**Run the following command from the project root directory:**

```bash
docker compose ps -a
```

If no containers are displayed, first check which services are configured:

```bash
docker compose config --services
```

You should see the following services:

```text
postgres
crm
redpanda-0
redpanda-1
redpanda-2
forex
cdr
console
sftp
```

### 2. Start the Environment

Start all the configured services:

```bash
docker compose up -d
```

Once the command finishes, check the status of the containers:

```bash
docker compose ps -a
```

**Expected result:** Services that are expected to remain running should display a healthy status, for example:

```text
Up 38 minutes (healthy)
```

*Note: Some data generator containers may finish their tasks and exit. Check their logs to determine whether they completed successfully.*

---

### 3. Connect to the `wtc_analytics` Database

Connect to PostgreSQL using:

```bash
docker compose exec postgres \
    psql -U postgres -d wtc_analytics
```

If successful, you should see:

```text
wtc_analytics=#
```

This means you are connected to the database and can execute SQL queries.

### 4. Verify Your Database Connection

Check whether you are connected to the expected database using the expected account:

```sql
SELECT current_database(), current_user;
```

**Expected result:**

```text
 current_database | current_user
------------------+--------------
 wtc_analytics    | postgres
```

---

### 5. Check That the Four Schemas Exist

Run the following query:

```sql
SELECT schema_name
FROM information_schema.schemata
WHERE schema_name IN (
    'cdr_data',
    'crm_data',
    'forex_data',
    'prepared_layers'
);
```

**Expected result:**

```text
    schema_name
-----------------
 cdr_data
 crm_data
 forex_data
 prepared_layers
(4 rows)
```

The four schemas should be present in the `wtc_analytics` database.

---

### 6. Test Read and Write Permissions

Run the following SQL statements:

```sql
BEGIN;

CREATE TABLE cdr_data.__m3_access_test (
    id INTEGER PRIMARY KEY,
    description TEXT
);

INSERT INTO cdr_data.__m3_access_test
VALUES (1, 'Testing database write access');

SELECT * FROM cdr_data.__m3_access_test;

UPDATE cdr_data.__m3_access_test
SET description = 'Testing database update access'
WHERE id = 1;

DELETE FROM cdr_data.__m3_access_test
WHERE id = 1;

ROLLBACK;
```

**Expected result:**

```text
BEGIN
CREATE TABLE
INSERT 0 1

 id |          description
----+-------------------------------
  1 | Testing database write access
(1 row)

UPDATE 1
DELETE 1
ROLLBACK
```

**Why do we use `ROLLBACK`?**

`ROLLBACK` cancels all the changes made during the transaction.

This ensures that the test table and its data are not permanently saved in the project's actual database.

The test checks whether the database account can:

- Create a table.
- Insert data.
- Read data.
- Update data.
- Delete data.

---

### 7. Check the Published Ports

To inspect the ports exposed by your running containers, execute:

```bash
docker compose ps
```

This displays the port mappings configured for the services.

### 8. Check Whether PostgreSQL Is Reachable

Run:

```bash
nc -vz localhost 15432
```

A successful connection should produce output similar to:

```text
Connection to localhost 15432 port [tcp/*] succeeded!
```

This confirms that PostgreSQL is reachable through port `15432` on your local machine.

---

### 9. Check and Inspect Service Failures

If a service fails to start or does not become healthy, inspect its logs.

**View the latest 100 log lines from all services:**

```bash
docker compose logs --tail=100
```

**Inspect PostgreSQL logs:**

```bash
docker compose logs postgres
```

**Inspect the first Redpanda node's logs:**

```bash
docker compose logs redpanda-0
```

The logs help identify errors that may prevent services from starting or operating correctly.

---

### 10. Exit the PostgreSQL Terminal

When you have finished executing your SQL queries, exit the PostgreSQL command-line interface:

```sql
\q
```

This returns you to your normal Linux terminal.

---

## Day 1 Completion Checklist

- [ ] Confirmed that Docker Compose recognises all required services.
- [ ] Started the project environment successfully.
- [ ] Checked the status and health of the containers.
- [ ] Connected to the `wtc_analytics` database.
- [ ] Verified the database name and connected user.
- [ ] Confirmed that all four schemas exist.
- [ ] Tested database read and write permissions.
- [ ] Checked the published ports.
- [ ] Confirmed that PostgreSQL is reachable.
- [ ] Inspected and documented any service failures.