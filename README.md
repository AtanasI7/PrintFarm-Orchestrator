# PrintFarm Orchestrator

A backend that gives print jobs to a farm of 3D printers and follows every print until it is done.
The printers are simulated, so you can try the whole system on your computer.

**Stack:** Python 3.13, FastAPI, PostgreSQL, MongoDB, RabbitMQ, Docker Compose, pytest, ruff

## Run it

You only need [Docker Desktop](https://www.docker.com/products/docker-desktop/). Run the commands in the project folder.

1. Start everything and create the tables:

   ```powershell
   copy .env.example .env
   docker compose up --build -d
   docker compose exec api alembic upgrade head
   ```

   On Linux or macOS use `cp` instead of `copy`.

2. Add demo data, 5 printers and 20 jobs:

   ```powershell
   docker compose exec api python -m app.seed
   ```

3. Start the simulated printers and leave this terminal open (`Ctrl+C` stops them). The numbers are the
   printer ids that the previous command showed:

   ```powershell
   docker compose exec api python -m simulator 1 2 3 4 5
   ```

4. Open http://localhost:8000/docs and run `POST /dispatch/auto/start`. The printers start to print.

5. Refresh http://localhost:8000/stats to see the `queued` jobs go down and the `completed` ones go up.

To stop everything: `docker compose down`. To also delete the data: `docker compose down -v`.

## How it works

```mermaid
flowchart TD
    API[API + dispatcher] -->|1: print this job| MQ[[RabbitMQ]]
    MQ -->|2: job| SIM[Simulated printers]
    SIM -->|3: started, completed, temperatures| MQ
    MQ -->|4: reports| CON[Consumer]
    CON -->|5: job status| PG[(PostgreSQL)]
    CON -->|5: temperatures| MG[(MongoDB)]
```

- **API + dispatcher** accepts the jobs, keeps them in PostgreSQL and picks a free printer for each one.
  The material must match and the filament must be enough. Jobs with a higher priority go first.
- **Simulator** plays the printers. It "prints" the job and reports what happens. One minute of printing
  takes one second.
- **Consumer** reads the reports and saves them: the job status in PostgreSQL, the temperatures in MongoDB.

The three programs never call each other. They talk only through RabbitMQ and the databases, so if the
consumer stops, the messages wait for it.

## The life of one print

| | What happens | Where you see it | Job status |
|---|---|---|---|
| 1 | You add a job with `POST /jobs` | API response | `queued` |
| 2 | The dispatcher gives it to a free printer | API log: `job 7 goes to printer 1` | `assigned` |
| 3 | The printer starts | Simulator: `job 7 started, 0%` | `printing` |
| 4 | The printer reports its progress | Simulator: `job 7 progress, 25%` | `printing` |
| 5 | The print is ready and the printer is free again | Consumer log: `now it is completed` | `completed` |

To watch the API and the consumer live, run this in a second terminal:

```powershell
docker compose logs -f api consumer
```

**When a print fails:** about 1 of 10 prints fails on purpose. The job goes back to the queue and gets up to
3 attempts. The printer stays in `error` and gets no new jobs until you "repair" it with
`PATCH /printers/{id}` and `{"status": "idle"}`.

## More documentation

- [Full guide](docs/guide.md): all commands, endpoints, migrations, local development and tests
- [How the dispatcher picks a printer](docs/dispatch.md) (in Bulgarian)
- [The whole flow in detail](docs/flow.md) and [the short version](docs/flow-short.md) (in Bulgarian)

## Built with AI assistance

This project was built with the help of Claude Code. Claude wrote most of the code.
I set the goals and reviewed every step before it was committed.
