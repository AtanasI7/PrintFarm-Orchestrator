# PrintFarm Orchestrator

Backend system that dispatches print jobs to a farm of simulated 3D printers
and tracks their state and telemetry.

**Stack:** Python 3.13, FastAPI, PostgreSQL, MongoDB, RabbitMQ, Docker Compose, pytest, ruff.

> Work in progress. See the project plan for the stages.

## Run tests locally (without Docker)

```powershell
py -3.13 -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt

ruff check .
pytest
```

## Run the API locally

```powershell
uvicorn app.main:app --reload
```

Open http://localhost:8000/docs for the Swagger UI and http://localhost:8000/health for the health check.
