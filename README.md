# PrintFarm Orchestrator

Backend system that dispatches print jobs to a farm of simulated 3D printers
and tracks their state and telemetry.

**Stack:** Python 3.13, FastAPI, PostgreSQL, MongoDB, RabbitMQ, Docker Compose, pytest, ruff.

> Work in progress. See the project plan for the stages.

## Services

| Service    | What it does                               | URL / port                     |
|------------|--------------------------------------------|--------------------------------|
| `api`      | FastAPI application                        | http://localhost:8000/docs     |
| `consumer` | Saves the events and telemetry from the printers | no port                  |
| `postgres` | SQL database: printers and print jobs      | `localhost:5432`               |
| `mongo`    | NoSQL database: printer telemetry          | `localhost:27017`              |
| `rabbitmq` | Message broker between dispatcher and printers | http://localhost:15672 (UI) |

## Run with Docker (recommended)

Requires Docker Desktop to be running.

1. Create your local `.env` file (only the first time):

   ```powershell
   copy .env.example .env
   ```

2. Build and start everything in the background:

   ```powershell
   docker compose up --build -d
   ```

3. Check that all services are running. `postgres`, `mongo` and `rabbitmq` should be `healthy`:

   ```powershell
   docker compose ps
   ```

4. Create the database tables (the first time, and after every new migration):

   ```powershell
   docker compose exec api alembic upgrade head
   ```

5. Open:
   - http://localhost:8000/health: should return `{"status":"ok"}`
   - http://localhost:8000/docs: Swagger UI
   - http://localhost:15672: RabbitMQ UI (user and password from `.env`)

### Useful commands

| Command | What it does |
|---|---|
| `docker compose up --build -d` | Start everything (rebuilds the API image after code changes) |
| `docker compose ps` | Show the status of the services |
| `docker compose logs -f api` | Follow the logs of one service, for example `api` or `consumer` (`Ctrl+C` to exit) |
| `docker compose down` | Stop everything. Data in the databases is kept |
| `docker compose down -v` | Stop everything **and delete all data** (volumes) |

### Remove everything (uninstall)

To delete everything this project created in Docker (containers, network, volumes with all data, and the images), run in the project folder:

```powershell
docker compose down -v --rmi all
```

- `down` stops and removes the containers and the network
- `-v` removes the volumes (**all database data is lost**)
- `--rmi all` removes the images: the API image and the `postgres`, `mongo` and `rabbitmq` images

After this, you can delete the project folder.

## Database migrations (Alembic)

| Command | What it does | In Django |
|---|---|---|
| `alembic revision --autogenerate -m "message"` | Create a migration from changes in the models | `makemigrations` |
| `alembic upgrade head` | Apply all new migrations | `migrate` |
| `alembic downgrade -1` | Undo the last migration (**dropped tables lose their data**) | `migrate <app> <previous>` |

Run them in the activated `.venv`, with `postgres` running in Docker.

## Local development (without Docker for the API)

Used for running tests and linting, and for editor autocompletion.

```powershell
py -3.13 -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
```

Run the checks (the same ones CI runs on GitHub). The tests need PostgreSQL, MongoDB and RabbitMQ, so start them first.
They use separate databases, both named `printfarm_test`, and never touch your data:

```powershell
docker compose up -d postgres mongo rabbitmq
ruff check .
ruff format --check .
pytest
```

Run only the API on your machine (the databases can still run in Docker):

```powershell
uvicorn app.main:app --reload
```

## Demo data

Adds 5 printers and 20 queued jobs, in the activated `.venv`, with `postgres` running in Docker:

```powershell
python -m app.seed
```

It never changes or deletes your data, and a second run adds nothing. At the end it prints the
command that starts the simulator for all printers. Then turn on the automatic dispatch with
`POST /dispatch/auto/start` and follow the progress in http://localhost:8000/stats.

## Manual and automatic dispatch

| Endpoint | What it does |
|---|---|
| `POST /dispatch` | One round by hand: gives queued jobs to free printers |
| `POST /dispatch/auto/start` | Turns the automatic dispatch on: a round every 2 seconds |
| `POST /dispatch/auto/stop` | Turns it off. Prints that have started continue |
| `GET /dispatch/auto` | Is it on or off? |

The automatic dispatch is off when the API starts. The manual one always works.

## Statistics

`GET /stats` counts the printers and the jobs by status at this moment, and shows what percent of
all printers are printing. A job counts as `failed` only after its third failed attempt.

## Printer telemetry

`GET /printers/{id}/telemetry` returns the latest measurements of one printer from MongoDB, the
newest first. `?limit=10` sets how many (50 by default, at most 100).

## Run the simulated printers

The simulator is a separate program that plays the printers. Give it the ids of the printers,
in the activated `.venv`, with `rabbitmq` running in Docker:

```powershell
python -m simulator 1 2 3
```

Each printer takes jobs from its own queue (`printer.1`, `printer.2`, ...) and "prints" them:
one minute of the job takes one second. Press `Ctrl+C` to stop; an unfinished job goes back to its queue.

While it prints, each printer reports to the queue `printer.events`: `started`, `progress`, then
`completed` or `failed`. About 1 of 10 prints fails, on purpose.

Every 2 seconds it also sends telemetry (nozzle and bed temperature, progress) to the queue
`printer.telemetry`.

## The consumer

The consumer is a separate program too. `docker compose up` starts it together with the API.
It reads `printer.events` and updates the job and its printer in PostgreSQL. It also reads
`printer.telemetry` and saves every measurement in the MongoDB collection `telemetry`.
See what it does with `docker compose logs -f consumer`.

| Event | Job | Printer |
|---|---|---|
| `started` | `printing`, sets `started_at`, `attempts` + 1 | `printing` |
| `progress` | no change | no change |
| `completed` | `completed`, sets `finished_at` | `idle`, free for the next job |
| `failed` | back to `queued`; after 3 attempts `failed`, sets `finished_at` | `error`, until you set it back to `idle` with `PATCH /printers/{id}` |

The next `POST /dispatch` gives a job from the queue to a free printer again.
Events can wait: if the consumer is stopped, they stay in the queue and it reads them on the next start.

To run it on your machine instead, for example while you change its code, stop the one in Docker first.
Only one consumer should run at a time, so that the events are saved in the right order:

```powershell
docker compose stop consumer
python -m consumer
```

## Known limitations

- The filament of a printer (`filament_remaining_g`) does not go down after a print yet. The
  dispatcher only checks that it is enough for the job. Change it by hand with `PATCH /printers/{id}`.

## Built with AI assistance

This project was built with the help of Claude Code. Claude wrote most of the code.
I set the goals and reviewed every step before it was committed.
