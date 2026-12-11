# Data Engineering Project 2024

See https://dev.curriculum.wethinkco.de/dataengineering/de-project/project-intro/ for instructions.

## Project overview

This repository contains the code and infrastructure for our Data Engineering group project. The project uses Docker to run the services required to ingest, process, stream, and store data.

## Prerequisites

Before setting up the project, ensure you have:

- Git
- Docker Desktop with Docker Compose
- Python 3 installed
- At least 8 CPU cores and 8 GB RAM allocated to Docker
- At least 1 GB swap and 64 GB virtual disk space

On Docker Desktop, enable Resource Saver with a 5-minute timeout.

## Local setup

### 1. Clone the repository

Clone your fork of the project and navigate into the project directory:

```powershell
git clone git@gitlab.wethinkco.de:starters/data-engineering-project-2024.git
cd data-engineering-project-2024-group-11
```

### 2. Configure environment variables

Create your local environment file from the example:

```powershell
Copy-Item .env.example .env
```

Open `.env` and set your SFTP password:

```dotenv
SFTP_PASSWORD=your_password_here
```

Do not commit `.env` or share its contents. It is excluded from Git.

### 3. Generate the SFTP configuration

The SFTP service uses a JSON configuration file generated from the local environment file.

Run this command from the project root:

```powershell
python generate_sftp_config.py
```

This generates:

```text
volumes/config/sftp/config.json
```

The generated configuration contains credentials and is excluded from Git. Each team member must generate their own local copy.

### 4. Start the Docker services

Once the SFTP configuration has been generated, start the services:

```powershell
docker compose up -d
```

Check the container status:

```powershell
docker compose ps -a
```

Some data-generator containers may exit after completing their work. Check their logs if you need to confirm whether they completed successfully:

```powershell
docker compose logs <service-name>
```

## Monitoring

The stack includes Prometheus and Grafana for the stream worker metrics.

- Prometheus: <http://localhost:19090>
- Grafana: <http://localhost:13000>
- Stream worker metrics: <http://localhost:18090/metrics>
- Grafana dashboard: **Dashboards → HVS Monitoring → HVS Stream Worker**

Grafana uses `Prometheus` as its provisioned default datasource. Set
`GRAFANA_ADMIN_USER` and `GRAFANA_ADMIN_PASSWORD` in `.env` to change the
Grafana login. The default local password is `admin`.

Start or update the monitoring services with:

```powershell
docker compose up -d prometheus grafana
docker compose ps prometheus grafana
```

## Running tests

The test suite uses `pytest` to discover and run every test file named `test_*.py` under `tests/`. The current suites are `test_api.py`, `test_schema.py`, and `test_sftp.py`. New test files following that naming pattern are included automatically.

On Windows, create and prepare a virtual environment from the project root:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r api\requirements.txt -r cdr\requirements.txt pytest httpx
```

Run all tests with:

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

`run_tests.sh` runs Flake8 on the shared JSON logging utility and its test, then runs the full `pytest` suite from the project root. It is a Bash script; run it from Git Bash or WSL after installing the dependencies in the Python environment available to that shell:

```bash
bash ./run_tests.sh
```

## dbt setup

The `wtc_analytics` dbt project is in `dbt/wtc_analytics`, with connection settings in `dbt/profiles.yml`.
Install dbt and run commands from the project root. The `sample` target loads the
included CDR, CRM, and forex seeds into `prepared_layers` and points the staging
sources at those seed tables. The `dev` target reads the live raw schemas.
If your local PostgreSQL password differs from the profile's `postgres` default,
set `DBT_PASSWORD` for this PowerShell session before running dbt:

```powershell
$env:DBT_PASSWORD = [System.Net.NetworkCredential]::new('', (Read-Host 'PostgreSQL password' -AsSecureString)).Password
python -m pip install -r dbt\requirements.txt
dbt debug --project-dir dbt\wtc_analytics --profiles-dir dbt --target sample
dbt seed --project-dir dbt\wtc_analytics --profiles-dir dbt --target sample
dbt run --project-dir dbt\wtc_analytics --profiles-dir dbt --target sample
dbt test --project-dir dbt\wtc_analytics --profiles-dir dbt --target sample
```

## Setup verification

### PostgreSQL

Connect to the production database:

```powershell
docker compose exec postgres psql -U postgres -d wtc_prod
```

Check the current database and user:

```sql
SELECT current_database(), current_user;
```

Check the PostgreSQL replication setting required for CDC:

```sql
SHOW wal_level;
```

The expected value is:

```text
logical
```

The PostgreSQL initialization script creates the project databases and CRM source tables when the PostgreSQL data directory is initialized for the first time.

### SFTP

The SFTP service is exposed on host port `10022`, mapped to container port `22`.

Connect using:

```powershell
sftp -P 10022 cdr_data@localhost
```

Enter the password configured in your local `.env` file.

The SFTP username is `cdr_data`. The expected starting directory is `/sftp`.

## Important configuration notes

- Do not commit `.env`.
- Do not commit `volumes/config/sftp/config.json`.
- Do not commit persistent Docker data under `volumes/data/`.
- If you change the SFTP password, regenerate the configuration and recreate the SFTP container.
- The PostgreSQL initialization scripts run automatically only when the database data directory is first initialized. Existing persistent data is not automatically reinitialized.

## Project documentation

Refer to the original [WeThinkCode project brief](https://dev.curriculum.wethinkco.de/dataengineering/de-project/project-intro/) for the complete project requirements and deliverables.

## Redpanda Storage Configuration

### Persistent storage

The Redpanda cluster uses three independent Docker-managed named volumes for broker data:

| Broker | Docker volume |
|---|---|
| redpanda-0 | `redpanda-0` |
| redpanda-1 | `redpanda-1` |
| redpanda-2 | `redpanda-2` |

Each broker has its own persistent volume mounted at `/var/lib/redpanda/data`.

### Why named volumes are used

During local development on Windows, the original Redpanda data directories were mounted from the Windows filesystem using Docker bind mounts. This setup resulted in filesystem I/O errors, including `Input/output error`, `statvfs failed`, and `dma_write` failures.

The broker data mounts were changed to Docker-managed named volumes to avoid relying on Windows bind mounts for Redpanda's broker storage.

After the change, all three brokers started successfully and passed cluster health checks:

- All three nodes recognised.
- No nodes down.
- No leaderless partitions.
- No under-replicated partitions.
- Previous filesystem I/O errors were no longer reproduced.

### Starting Redpanda

Start the brokers with:

```powershell
docker compose up -d redpanda-0 redpanda-1 redpanda-2
```

Check their status:

```powershell
docker compose ps
```

Check cluster health:

```powershell
docker compose exec redpanda-0 rpk cluster health
```

A healthy cluster should report:

```text
Healthy: true
Unhealthy reasons: []
Nodes down: []
Leaderless partitions (0): []
Under-replicated partitions (0): []
```

List available topics:

```powershell
docker compose exec redpanda-0 rpk topic list
```

### Important storage notes

- Docker-managed named volumes persist when containers are stopped or recreated.
- Each broker must retain its own separate data volume.
- Do not use `docker compose down -v` or `docker volume prune` during normal project cleanup. These commands can remove persistent data.
- Existing Windows-based Redpanda data directories have been retained as backups. They have not been migrated into the new named volumes.
- The named volumes currently contain a fresh Redpanda cluster state. Existing topics or messages from the previous storage directories should not be assumed to be available.
