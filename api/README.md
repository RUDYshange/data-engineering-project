# Usage API — Setup and Docker Compose Guide

This guide explains how to prepare the Python environment, configure the API credentials, run the API locally, and build and run the API with Docker Compose.

The commands in this guide assume the repository has this general structure:

```text
data-engineering-project-2024-group-11/
├── .venv/                     # Local Python virtual environment (created by you)
├── .env                       # Local API credentials; do not commit this file
├── .env.example               # Credential placeholders; safe to commit
├── .gitignore
├── docker-compose.yml
└── api/
    ├── README.md              # This guide
    ├── __init__.py
    ├── Dockerfile
    ├── main.py
    ├── schema.py
    └── requirements.txt
```

> **Important:** Run the `docker compose` commands from the repository root — the directory containing `docker-compose.yml`. Docker Compose automatically reads the root `.env` file when it loads the Compose project. This README can live inside `api/`, but the `.env` file should remain beside `docker-compose.yml`.

The examples use port `18089`, the `/health` endpoint, and the curriculum API route `GET /data_usage`.

---

## 1. Open the project directory

Open a terminal and move to the repository root. For example:

```bash
cd ~/Documents/workspace/WTC_/DE/capstone/d5-api-models/data-engineering-project-2024-group-11
```

Check that you are in the correct directory:

```bash
pwd
ls
```

You should see `docker-compose.yml` and the `api/` directory.

All paths and commands below assume that your terminal is at this repository root unless a step says otherwise.

## 2. Create and activate the Python virtual environment

A virtual environment keeps this project's Python packages separate from the system Python installation and from other projects.

Create it if it does not already exist:

```bash
python3 -m venv .venv
```

Activate it:

```bash
source .venv/bin/activate
```

When it is active, your terminal prompt should begin with `(.venv)`.

To confirm which Python executable is being used:

```bash
which python
python --version
```

The `which python` result should point to the repository's `.venv/bin/python`.

> If creating the environment fails because the `venv` module is unavailable on Pop!_OS/Ubuntu, install the matching system package (usually `python3-venv`) and retry.

## 3. Install the API dependencies

The API's Python dependencies are listed in `api/requirements.txt`.

With the virtual environment activated, run this from the repository root:

```bash
python -m pip install --upgrade pip
python -m pip install -r api/requirements.txt
```

Check that the main packages can be imported:

```bash
python -c "import fastapi, uvicorn, pydantic, pytest, httpx; print('API and test dependencies are available')"
```

The requirements file should include the packages used by the API and its tests, such as:

- `fastapi` — the web framework used to define the API endpoints.
- `uvicorn[standard]` — the server that runs the FastAPI application.
- `pydantic` — validates the API request and response data models.
- `pytest` — runs the automated tests.
- `httpx` — supports FastAPI's `TestClient` in tests.

If your team maintains a single shared requirements file at the repository root instead, use that agreed file and path. Avoid keeping conflicting dependency lists in two places.

## 4. Configure the API username and password

The API uses HTTP Basic Authentication. Its expected username and password are read from these environment variables:

```text
API_USERNAME
API_PASSWORD
```

These are API login credentials. They are **not** the PostgreSQL username or password.

### 4.1 Create the root `.env` file

Create the file in the repository root, beside `docker-compose.yml` — not inside `api/`:

```bash
nano .env
```

Add your locally agreed development credentials:

```dotenv
API_USERNAME=capstone_user
API_PASSWORD=replace_this_with_a_long_local_password
```

Replace the example password with a password you choose for local development. If your team has agreed on shared development credentials, use the team's values instead.

Save and close the file. Restrict its permissions on Linux:

```bash
chmod 600 .env
```

### 4.2 Keep `.env` out of Git

Check that the repository-root `.gitignore` contains:

```gitignore
.env
```

It is safe to commit an `.env.example` file containing placeholders, for example:

```dotenv
API_USERNAME=replace_with_local_username
API_PASSWORD=replace_with_local_password
```

Do not put real passwords in `.env.example`, source code, this README, screenshots, test fixtures, or Git commits. Do not run `git add .env`.

### 4.3 How Docker Compose receives the credentials

The API service in `docker-compose.yml` should pass the root `.env` values into the container. The relevant part should be equivalent to:

```yaml
services:
  api:
    environment:
      API_USERNAME: ${API_USERNAME:?Set API_USERNAME in the root .env file}
      API_PASSWORD: ${API_PASSWORD:?Set API_PASSWORD in the root .env file}
```

Keep the other settings already used by your team, such as the service name, network, container name, and port mapping. Do not add a second `api:` service if one already exists.

## 5. Run the API locally (without Docker)

This is useful when developing or debugging Python code before rebuilding the container.

First, make sure you are at the repository root and that `.venv` is active. Load the credentials from `.env` into the current terminal session:

```bash
set -a
source .env
set +a
```

Then start Uvicorn:

```bash
python -m uvicorn api.main:app --reload --host 0.0.0.0 --port 18089
```

The command uses `api.main:app` because `main.py` is inside the `api` Python package and the FastAPI instance is named `app`.

You should see a message similar to:

```text
Uvicorn running on http://0.0.0.0:18089
```

While the server is running, open another terminal (or browser) and visit:

- API documentation: <http://localhost:18089/docs>
- Health endpoint: <http://localhost:18089/health>

Stop the local server with `Ctrl+C`.

> The local server and the Docker container both use port `18089`. Stop one before starting the other, otherwise the second process may report that the port is already in use.

## 6. Build and run the API with Docker Compose

Use Docker Compose from the repository root, where `docker-compose.yml` and `.env` are located.

### 6.1 Check the Compose configuration

```bash
docker compose config
```

This checks whether the Compose file can be parsed and whether required environment variables are available. Do not share the full output publicly if it displays credentials.

### 6.2 Build and start the API

```bash
docker compose up -d --build api
```

What this command does:

- `up` creates and starts the service.
- `-d` runs it in the background (detached mode).
- `--build` rebuilds the API image before starting it.
- `api` tells Compose to start the API service.

### 6.3 Check the container status

```bash
docker compose ps
```

The API should show a running status and a port mapping similar to:

```text
0.0.0.0:18089->18089/tcp
```

### 6.4 Check the API logs

```bash
docker compose logs --tail=50 api
```

A successful startup should include messages similar to:

```text
Application startup complete.
Uvicorn running on http://0.0.0.0:18089
```

To follow new log messages continuously:

```bash
docker compose logs -f api
```

Press `Ctrl+C` to stop following the logs. This does not stop the container.

### 6.5 Stop the API container

```bash
docker compose stop api
```

To start it again without rebuilding:

```bash
docker compose start api
```

To stop and remove the API container (but not delete your source files):

```bash
docker compose rm -f -s api
```

Use `docker compose down` only when you intend to stop and remove the Compose project's containers and network; it affects the other services in the Compose project too. Do not use project reset scripts without checking whether they delete stored data.

## 7. Test the API

The examples below assume that the API container is running and that you have replaced the sample credentials with the values in your root `.env` file.

### 7.1 Open the interactive API documentation

Visit:

<http://localhost:18089/docs>

FastAPI's documentation page lists the available endpoints and lets you try them interactively.

### 7.2 Test the health endpoint

```bash
curl -i -u "capstone_user:replace_this_with_a_long_local_password" \
  http://localhost:18089/health
```

Use your actual local development credentials. A successful authenticated health check should return HTTP `200`.

### 7.3 Test the usage endpoint with valid credentials

The curriculum request uses `GET /data_usage` with the three query parameters:

```bash
curl -i -u "capstone_user:replace_this_with_a_long_local_password" \
  "http://localhost:18089/data_usage?msisdn=2712345678&start_time=20240101010203&end_time=20240101010203"
```

For the Day 5 static-response implementation, a successful request should return HTTP `200` and the JSON response matching the agreed API example. Replace the example credentials with the values from `.env`.

### 7.4 Test incorrect credentials

```bash
curl -i -u "wrong_user:wrong_password" \
  "http://localhost:18089/data_usage?msisdn=2712345678&start_time=20240101010203&end_time=20240101010203"
```

The expected result is HTTP `401 Unauthorized`.

## 8. Run the automated tests

With the virtual environment activated, run the tests from the repository root:

```bash
python -m pytest -v
```

This should discover the test files under `tests/`, including the API authentication and schema tests.

If the team-provided test runner is available, use:

```bash
./run_tests.sh
```

The shared test runner may also run linting or other project checks. Follow the team's current version of that script.

## 9. Dockerfile and Compose build configuration

The API package imports modules using paths such as:

```python
from api.schema import UsageRequest, UsageResponse
```

The container therefore needs to preserve the `api/` package directory. The current recommended layout is to build with the repository root as the context and use `api/Dockerfile` as the Dockerfile.

The relevant Compose build settings should be equivalent to:

```yaml
services:
  api:
    build:
      context: .
      dockerfile: api/Dockerfile
```

The Dockerfile should copy the API package into the image and start Uvicorn using the package-qualified module path:

```dockerfile
FROM python:3.10-slim

WORKDIR /app

COPY api/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY api/ ./api/

EXPOSE 18089

CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "18089"]
```

This example assumes the API dependencies are in `api/requirements.txt`. If the team has placed the shared requirements file elsewhere, adjust the `COPY` source to match the repository's actual agreed location.

Also make sure `api/__init__.py` exists:

```bash
touch api/__init__.py
```

If your team has already standardised a different Dockerfile or Compose arrangement, keep the shared version and ensure it provides the same package structure and startup command. Avoid independently changing shared Compose configuration without coordinating with the team.

## 10. Troubleshooting

### `ModuleNotFoundError: No module named 'api'`

Check that:

1. `api/__init__.py` exists.
2. The Docker build context is the repository root (`context: .`).
3. The Dockerfile copies `api/` into `/app/api/` rather than copying only `main.py` into `/app`.
4. The startup command is `uvicorn api.main:app ...`, not `uvicorn main:app ...`.
5. You rebuilt the image after changing the Dockerfile:

   ```bash
   docker compose up -d --build api
   ```

### `API_USERNAME` or `API_PASSWORD` is not set

Check that the `.env` file is in the repository root beside `docker-compose.yml`, and that the variable names match exactly:

```dotenv
API_USERNAME=...
API_PASSWORD=...
```

Then check the Compose configuration and start the service again.

### Port `18089` is already in use

The API may already be running in Docker or as a local Uvicorn process. Check:

```bash
docker compose ps
```

Stop the local server with `Ctrl+C`, or stop the container with:

```bash
docker compose stop api
```

Then start the version you intend to use.

### Container exits immediately

Inspect the logs:

```bash
docker compose logs --tail=100 api
```

Read the first Python traceback line that refers to your project code. It usually identifies the module or configuration that prevented startup.

### Compose warns that `version` is obsolete

A warning that the top-level Compose `version` attribute is obsolete is not, by itself, a startup failure. Compose ignores that attribute. The team can remove the obsolete `version:` line from the shared Compose file in a separate cleanup change.

---

## Quick reference

Run these from the repository root:

```bash
# Create and activate the local environment (create only once)
python3 -m venv .venv
source .venv/bin/activate

# Install API dependencies
python -m pip install -r api/requirements.txt

# Run tests
python -m pytest -v

# Check Compose configuration
docker compose config

# Build and start the API
docker compose up -d --build api

# Check container status and logs
docker compose ps
docker compose logs --tail=50 api

# Stop only the API service
docker compose stop api
```
