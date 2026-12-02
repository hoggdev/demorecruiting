# Arvaya Recruiting & Onboarding Hub

Phase 1 demo of a containerized applicant-tracking and onboarding workspace. FastAPI serves a single `index.html` (Tailwind, Alpine.js, Chart.js, and Lucide from CDNs) and talks to PostgreSQL 16. There is no Node build.

## Start on Windows

From this folder in PowerShell:

```powershell
docker compose up -d --build
```

Open [http://localhost:8095](http://localhost:8095).

The first boot waits for Postgres, creates the seven tables, and seeds Arvaya demo jobs, candidates, scorecards, notes, onboarding tasks, and the audit log. Give it a few seconds, then refresh if the page loads before the API is ready.

Postgres is published on **localhost:5438** so it does not collide with a local Windows install on 5432.

| | |
|---|---|
| Host | `localhost` |
| Port | `5438` |
| Database | `arvaya_recruiting` |
| User | `arvaya` |
| Password | `arvaya` |

The web app is on host port **8095** (container port 8000). Code is bind-mounted into the container, and Uvicorn runs with `--reload`.

The browser needs internet access once so Tailwind, Alpine, Chart.js, and Lucide can load.

## Reset the demo

```powershell
docker compose down -v
docker compose up -d --build
```

## Logs

```powershell
docker compose logs -f web
docker compose ps
```

## What to click

- **Job Postings** — open a requisition on its own: posting copy, stage funnel, keyword coverage, and the people on that slate.
- **Pipeline** — Maya Chen is a silver medalist: rejected for Solutions Architect and active in HM Interview for Client Delivery PM. Jordan Hale is on two open roles. Switch between the table and the stage board, and filter with a job's target keywords.
- **Talent pool** — search "silver" or a skill, then use **Link to open job**. Past applications stay on the person.
- **Candidate drawer** — edit a profile or stage and save. The Activity tab records `field: old value → new value` with the person selected in **Acting as**.
- **Onboarding** — Priya Nair is hired and Marcus Webb is in offer. The Box, Box Sign, and mailbox cards are labeled placeholders. Moving someone to Offer or Hired creates the six-task checklist the first time.
- **Overview** — open roles, interviews, stage mix, source mix, and job health.

Interactive API docs: [http://localhost:8095/docs](http://localhost:8095/docs). The workspace payload is `GET /api/state`.
