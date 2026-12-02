"""Arvaya Recruiting & Onboarding Hub — FastAPI application."""

from __future__ import annotations

import re
import time
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from database import (
    ACTION_TYPES,
    EMPLOYMENT_TYPES,
    EVALUATOR_TYPES,
    JOB_STATUSES,
    NOTE_TYPES,
    OFFER_STATUSES,
    ONBOARDING_TEMPLATE,
    POOL_STATUSES,
    RECOMMENDATIONS,
    RESUME_DIR,
    SOURCES,
    STAGES,
    TASK_CATEGORIES,
    TASK_STATUSES,
    engine,
    init_db,
)

INDEX_PATH = Path(__file__).resolve().parent / "index.html"
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
RESUME_EXTENSIONS = {".pdf", ".doc", ".docx", ".txt"}
RESUME_MEDIA_TYPES = {
    ".pdf": "application/pdf",
    ".txt": "text/plain; charset=utf-8",
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
ACTIVE_STAGES = {"Recruiter Screen", "HM Interview", "Final Round"}
MAX_RESUME_BYTES = 10 * 1024 * 1024

CANDIDATE_FIELDS = (
    "full_name",
    "email",
    "phone",
    "location",
    "linkedin_url",
    "current_title",
    "current_company",
    "skills_tags",
    "resume_summary",
    "pool_status",
    "box_folder_id",
    "box_sync_status",
)
APPLICATION_FIELDS = (
    "stage",
    "source",
    "expected_salary",
    "agreed_start_date",
    "offer_status",
    "disposition_reason",
)
JOB_FIELDS = (
    "title",
    "department",
    "location",
    "employment_type",
    "salary_range",
    "hiring_manager",
    "target_keywords",
    "posting_body",
    "status",
    "opened_date",
)
TASK_FIELDS = ("status", "assignee", "due_date", "compliance_note")

FIELD_LABELS = {
    "full_name": "Name",
    "email": "Email",
    "phone": "Phone",
    "location": "Location",
    "linkedin_url": "LinkedIn",
    "current_title": "Current title",
    "current_company": "Current company",
    "skills_tags": "Skills",
    "resume_summary": "Resume summary",
    "resume_filename": "Resume file",
    "pool_status": "Pool status",
    "box_folder_id": "Box folder",
    "box_sync_status": "Box sync status",
    "stage": "Stage",
    "source": "Source",
    "expected_salary": "Expected salary",
    "agreed_start_date": "Agreed start date",
    "offer_status": "Offer status",
    "disposition_reason": "Disposition reason",
    "status": "Status",
    "assignee": "Assignee",
    "due_date": "Due date",
    "compliance_note": "Compliance note",
    "title": "Job title",
    "target_keywords": "Target keywords",
    "posting_body": "Posting",
}


class APIModel(BaseModel):
    model_config = ConfigDict(extra="ignore")


class JobWrite(APIModel):
    title: str = Field(min_length=1, max_length=150)
    department: str = Field(min_length=1, max_length=100)
    location: str = Field(default="Charleston, SC / Remote", max_length=100)
    employment_type: str = Field(default="Full-Time", max_length=50)
    salary_range: str = Field(default="", max_length=80)
    hiring_manager: str = Field(default="", max_length=120)
    target_keywords: str = ""
    posting_body: str = ""
    status: str = "Open"
    opened_date: date | None = None
    actor: str = "Courtney Fabiano"


class JobPatch(APIModel):
    title: str | None = Field(default=None, max_length=150)
    department: str | None = Field(default=None, max_length=100)
    location: str | None = Field(default=None, max_length=100)
    employment_type: str | None = Field(default=None, max_length=50)
    salary_range: str | None = Field(default=None, max_length=80)
    hiring_manager: str | None = Field(default=None, max_length=120)
    target_keywords: str | None = None
    posting_body: str | None = None
    status: str | None = None
    opened_date: date | None = None
    actor: str = "Courtney Fabiano"

    @field_validator("opened_date", mode="before")
    @classmethod
    def blank_opened(cls, value):
        if value is None or value == "":
            return None
        return value


class CandidateCreate(APIModel):
    full_name: str = Field(min_length=1, max_length=150)
    email: str = Field(min_length=3, max_length=150)
    phone: str = Field(default="", max_length=50)
    location: str = Field(default="", max_length=100)
    linkedin_url: str = Field(default="", max_length=255)
    current_title: str = Field(default="", max_length=150)
    current_company: str = Field(default="", max_length=150)
    skills_tags: str = ""
    resume_summary: str = ""
    pool_status: str = "Active"
    job_id: int | None = None
    source: str = "Shared Inbox (recruiting@)"
    expected_salary: int = 0
    stage: str = "Inbound"
    actor: str = "Courtney Fabiano"

    @field_validator("job_id", "expected_salary", mode="before")
    @classmethod
    def blank_optional_number(cls, value):
        if value is None or value == "":
            return None if value is None or value == "" else value
        return value

    @field_validator("expected_salary", mode="before")
    @classmethod
    def blank_salary(cls, value):
        if value is None or value == "":
            return 0
        return value


class CandidatePatch(APIModel):
    full_name: str | None = Field(default=None, max_length=150)
    email: str | None = Field(default=None, max_length=150)
    phone: str | None = Field(default=None, max_length=50)
    location: str | None = Field(default=None, max_length=100)
    linkedin_url: str | None = Field(default=None, max_length=255)
    current_title: str | None = Field(default=None, max_length=150)
    current_company: str | None = Field(default=None, max_length=150)
    skills_tags: str | None = None
    resume_summary: str | None = None
    pool_status: str | None = None
    box_folder_id: str | None = Field(default=None, max_length=100)
    box_sync_status: str | None = Field(default=None, max_length=50)
    actor: str = "Courtney Fabiano"


class ApplicationCreate(APIModel):
    candidate_id: int
    job_id: int
    stage: str = "Inbound"
    source: str = "Internal Re-Match"
    expected_salary: int = 0
    disposition_reason: str = Field(default="", max_length=150)
    actor: str = "Courtney Fabiano"

    @field_validator("expected_salary", mode="before")
    @classmethod
    def blank_salary(cls, value):
        if value is None or value == "":
            return 0
        return value


class ApplicationPatch(APIModel):
    stage: str | None = None
    source: str | None = None
    expected_salary: int | None = None
    agreed_start_date: date | None = None
    offer_status: str | None = None
    disposition_reason: str | None = Field(default=None, max_length=150)
    actor: str = "Courtney Fabiano"

    @field_validator("expected_salary", "agreed_start_date", mode="before")
    @classmethod
    def blank_values(cls, value):
        if value is None or value == "":
            return None if not isinstance(value, int) else value
        return value

    @field_validator("expected_salary", mode="before")
    @classmethod
    def blank_salary(cls, value):
        if value is None or value == "":
            return 0
        return value


class ScorecardCreate(APIModel):
    evaluator_type: str = "Human"
    interview_stage: str = Field(min_length=1, max_length=80)
    keyword_fit_score: int = Field(ge=1, le=5)
    role_competency_score: int = Field(ge=1, le=5)
    communication_score: int = Field(ge=1, le=5)
    culture_add_score: int = Field(ge=1, le=5)
    recommendation: str
    strengths: str = ""
    concerns: str = ""
    actor: str = "Courtney Fabiano"


class NoteCreate(APIModel):
    body: str = Field(min_length=1)
    note_type: str = "Recruiting Note"
    application_id: int | None = None
    actor: str = "Courtney Fabiano"

    @field_validator("application_id", mode="before")
    @classmethod
    def blank_application(cls, value):
        if value is None or value == "" or value == 0:
            return None
        return value


class TaskPatch(APIModel):
    status: str | None = None
    assignee: str | None = Field(default=None, max_length=120)
    due_date: date | None = None
    compliance_note: str | None = Field(default=None, max_length=255)
    actor: str = "Courtney Fabiano"

    @field_validator("due_date", mode="before")
    @classmethod
    def blank_due(cls, value):
        if value is None or value == "":
            return None
        return value


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    RESUME_DIR.mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(title="Arvaya Recruiting & Onboarding Hub", lifespan=lifespan)


def jsonable(value):
    if isinstance(value, dict):
        return {key: jsonable(item) for key, item in value.items()}
    if isinstance(value, list):
        return [jsonable(item) for item in value]
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return value


def rows(conn, sql: str, params: dict | None = None) -> list[dict]:
    return [dict(row) for row in conn.execute(text(sql), params or {}).mappings()]


def one(conn, sql: str, params: dict) -> dict | None:
    row = conn.execute(text(sql), params).mappings().first()
    return dict(row) if row else None


def actor_name(value: str | None) -> str:
    name = (value or "").strip() or "Courtney Fabiano"
    if len(name) > 120:
        raise HTTPException(status_code=422, detail="Actor name is too long")
    return name


def payload_actor(model: APIModel) -> tuple[dict, str]:
    data = model.model_dump(exclude_unset=True)
    actor = actor_name(data.pop("actor", None) or getattr(model, "actor", None))
    return data, actor


def ensure_choice(value, allowed: tuple[str, ...], label: str) -> None:
    if value not in allowed:
        raise HTTPException(status_code=422, detail=f"Invalid {label}")


def ensure_email(value: str) -> str:
    email = value.strip()
    if not EMAIL_RE.match(email):
        raise HTTPException(status_code=422, detail="Enter a valid email address")
    return email


def display(value) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return format(value, "f")
    return str(value).strip() if isinstance(value, str) else str(value)


def human(value) -> str:
    shown = display(value)
    return shown if shown else "(empty)"


def summary_for(field: str, old, new) -> str:
    label = FIELD_LABELS.get(field, field.replace("_", " ").capitalize())
    return f"{label} changed from {human(old)} to {human(new)}"


def is_date_field(field: str) -> bool:
    return field.endswith("_date")


def coerce_value(field: str, value):
    if is_date_field(field):
        if value is None or value == "":
            return None
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        return date.fromisoformat(str(value)[:10])
    if field == "expected_salary":
        return int(value or 0)
    if isinstance(value, str):
        return value.strip()
    return value


def norm(field: str, value) -> str:
    if is_date_field(field):
        if value is None or value == "":
            return ""
        if isinstance(value, datetime):
            return value.date().isoformat()
        if isinstance(value, date):
            return value.isoformat()
        return str(value)[:10]
    if field == "expected_salary":
        return str(int(value or 0))
    if value is None:
        return ""
    return str(value).strip()


def field_changes(existing: dict, incoming: dict, allowed: tuple[str, ...]) -> list[tuple[str, object, object]]:
    changes = []
    for field in allowed:
        if field not in incoming:
            continue
        new_value = coerce_value(field, incoming[field])
        old_value = existing.get(field)
        if norm(field, old_value) == norm(field, new_value):
            continue
        changes.append((field, old_value if old_value is not None else "", new_value))
    return changes


def update_fields(conn, table: str, row_id: int, changes: list[tuple[str, object, object]], touch_updated: bool) -> None:
    if not changes:
        return
    assignments = [f"{field} = :{field}" for field, _old, _new in changes]
    params: dict = {"id": row_id}
    for field, _old, new in changes:
        params[field] = new
    if touch_updated:
        assignments.append("updated_at = NOW()")
    conn.execute(text(f"UPDATE {table} SET {', '.join(assignments)} WHERE id = :id"), params)


def log_activity(
    conn,
    candidate_id: int,
    actor: str,
    action_type: str,
    summary: str,
    application_id: int | None = None,
    field_name: str = "",
    old_value: str = "",
    new_value: str = "",
) -> None:
    if action_type not in ACTION_TYPES:
        raise HTTPException(status_code=500, detail="Unknown activity type")
    conn.execute(
        text(
            """
            INSERT INTO activity_logs (
                candidate_id, application_id, actor, action_type, field_name,
                old_value, new_value, summary
            ) VALUES (
                :candidate_id, :application_id, :actor, :action_type, :field_name,
                :old_value, :new_value, :summary
            )
            """
        ),
        {
            "candidate_id": candidate_id,
            "application_id": application_id,
            "actor": actor_name(actor),
            "action_type": action_type,
            "field_name": field_name or "",
            "old_value": old_value or "",
            "new_value": new_value or "",
            "summary": summary,
        },
    )


def log_field_change(conn, candidate_id: int, actor: str, action_type: str, application_id: int | None, field: str, old, new, summary: str | None = None) -> None:
    log_activity(
        conn,
        candidate_id,
        actor,
        action_type,
        summary or summary_for(field, old, new),
        application_id=application_id,
        field_name=field,
        old_value=display(old),
        new_value=display(new),
    )


def application_action(field: str) -> str:
    if field == "stage":
        return "Stage Changed"
    if field == "offer_status":
        return "Offer Placeholder Triggered"
    return "Profile Updated"


def touch_candidate(conn, candidate_id: int) -> None:
    conn.execute(text("UPDATE candidates SET updated_at = NOW() WHERE id = :id"), {"id": candidate_id})


def next_box_folder_id(conn) -> str:
    current = conn.execute(text("SELECT box_folder_id FROM candidates")).scalars().all()
    numbers = []
    for value in current:
        match = re.search(r"(\d+)$", value or "")
        if match:
            numbers.append(int(match.group(1)))
    return f"BOX-CAND-{max(numbers or [1000]) + 1}"


def seed_onboarding_tasks(conn, application_id: int, candidate_id: int, actor: str, job_title: str) -> None:
    for item in ONBOARDING_TEMPLATE:
        conn.execute(
            text(
                """
                INSERT INTO onboarding_tasks (
                    application_id, candidate_id, category, task_title, assignee,
                    due_date, status, compliance_note
                ) VALUES (
                    :application_id, :candidate_id, :category, :task_title, :assignee,
                    :due_date, 'Pending', :compliance_note
                )
                """
            ),
            {
                "application_id": application_id,
                "candidate_id": candidate_id,
                "category": item["category"],
                "task_title": item["task_title"],
                "assignee": item["assignee"],
                "due_date": date.today() + timedelta(days=item["due_in_days"]),
                "compliance_note": item["compliance_note"],
            },
        )
    log_activity(
        conn,
        candidate_id,
        actor,
        "Onboarding Updated",
        f"Onboarding checklist created (6 tasks) for {job_title}",
        application_id=application_id,
        field_name="checklist",
        old_value="",
        new_value="6 tasks",
    )


def maybe_seed_onboarding(conn, application: dict, actor: str, new_stage: str) -> None:
    if new_stage not in {"Offer", "Hired"}:
        return
    count = conn.execute(
        text("SELECT COUNT(*) FROM onboarding_tasks WHERE application_id = :id"),
        {"id": application["id"]},
    ).scalar_one()
    if int(count) > 0:
        return
    job = one(conn, "SELECT title FROM jobs WHERE id = :id", {"id": application["job_id"]})
    seed_onboarding_tasks(conn, application["id"], application["candidate_id"], actor, job["title"] if job else "the role")


def maybe_mark_hired(conn, candidate_id: int, actor: str, application_id: int) -> None:
    candidate = one(conn, "SELECT pool_status FROM candidates WHERE id = :id", {"id": candidate_id})
    if not candidate or candidate["pool_status"] == "Hired Employee":
        return
    old = candidate["pool_status"]
    conn.execute(
        text("UPDATE candidates SET pool_status = 'Hired Employee', updated_at = NOW() WHERE id = :id"),
        {"id": candidate_id},
    )
    log_field_change(
        conn,
        candidate_id,
        actor,
        "Profile Updated",
        application_id,
        "pool_status",
        old,
        "Hired Employee",
    )


def state_payload(conn) -> dict:
    jobs = rows(
        conn,
        """
        SELECT id, title, department, location, employment_type, salary_range,
               hiring_manager, target_keywords, posting_body, status, opened_date,
               (CURRENT_DATE - opened_date) AS days_open
        FROM jobs
        ORDER BY id
        """,
    )
    candidates = rows(
        conn,
        """
        SELECT id, full_name, email, phone, location, linkedin_url, current_title,
               current_company, skills_tags, resume_filename, resume_summary, pool_status,
               box_folder_id, box_sync_status, created_at, updated_at
        FROM candidates
        ORDER BY updated_at DESC, id DESC
        """,
    )
    applications = rows(
        conn,
        """
        SELECT id, candidate_id, job_id, stage, source, expected_salary, agreed_start_date,
               offer_status, disposition_reason, applied_at, updated_at
        FROM applications
        ORDER BY applied_at DESC, id DESC
        """,
    )
    scorecards = rows(
        conn,
        """
        SELECT id, application_id, candidate_id, evaluator_name, evaluator_type, interview_stage,
               keyword_fit_score, role_competency_score, communication_score, culture_add_score,
               overall_score, recommendation, strengths, concerns, created_at
        FROM scorecards
        ORDER BY created_at DESC, id DESC
        """,
    )
    notes = rows(
        conn,
        """
        SELECT id, candidate_id, application_id, author_name, note_type, body, created_at
        FROM candidate_notes
        ORDER BY created_at DESC, id DESC
        """,
    )
    tasks = rows(
        conn,
        """
        SELECT id, application_id, candidate_id, category, task_title, assignee,
               due_date, status, compliance_note
        FROM onboarding_tasks
        ORDER BY id
        """,
    )
    logs = rows(
        conn,
        """
        SELECT id, candidate_id, application_id, actor, action_type, field_name,
               old_value, new_value, summary, created_at
        FROM activity_logs
        ORDER BY created_at DESC, id DESC
        """,
    )

    jobs_by_id = {job["id"]: job for job in jobs}
    cards_by_app: dict[int, list[dict]] = {}
    cards_by_candidate: dict[int, list[dict]] = {}
    for card in scorecards:
        card["overall_score"] = float(card["overall_score"])
        job_id = next((app["job_id"] for app in applications if app["id"] == card["application_id"]), None)
        job = jobs_by_id.get(job_id) if job_id else None
        card["job_title"] = job["title"] if job else ""
        cards_by_app.setdefault(card["application_id"], []).append(card)
        cards_by_candidate.setdefault(card["candidate_id"], []).append(card)

    apps_by_candidate: dict[int, list[dict]] = {}
    for app in applications:
        job = jobs_by_id.get(app["job_id"], {})
        app_cards = cards_by_app.get(app["id"], [])
        scores = [card["overall_score"] for card in app_cards]
        app["job_title"] = job.get("title", "")
        app["department"] = job.get("department", "")
        app["job_location"] = job.get("location", "")
        app["target_keywords"] = job.get("target_keywords", "")
        app["job_status"] = job.get("status", "")
        app["hiring_manager"] = job.get("hiring_manager", "")
        app["average_score"] = round(sum(scores) / len(scores), 2) if scores else None
        app["scorecards"] = app_cards
        apps_by_candidate.setdefault(app["candidate_id"], []).append(app)

    notes_by_candidate: dict[int, list[dict]] = {}
    for note in notes:
        notes_by_candidate.setdefault(note["candidate_id"], []).append(note)
    tasks_by_candidate: dict[int, list[dict]] = {}
    for task in tasks:
        job_title = ""
        for app in applications:
            if app["id"] == task["application_id"]:
                job_title = app.get("job_title", "")
                break
        task["job_title"] = job_title
        tasks_by_candidate.setdefault(task["candidate_id"], []).append(task)
    logs_by_candidate: dict[int, list[dict]] = {}
    for entry in logs:
        logs_by_candidate.setdefault(entry["candidate_id"], []).append(entry)

    for candidate in candidates:
        candidate_cards = cards_by_candidate.get(candidate["id"], [])
        scores = [card["overall_score"] for card in candidate_cards]
        candidate["applications"] = apps_by_candidate.get(candidate["id"], [])
        candidate["scorecards"] = candidate_cards
        candidate["average_score"] = round(sum(scores) / len(scores), 2) if scores else None
        candidate["notes"] = notes_by_candidate.get(candidate["id"], [])
        candidate["onboarding_tasks"] = tasks_by_candidate.get(candidate["id"], [])
        candidate["activity_logs"] = logs_by_candidate.get(candidate["id"], [])

    for job in jobs:
        job_apps = [app for app in applications if app["job_id"] == job["id"]]
        job["applicant_count"] = len(job_apps)
        job["active_count"] = sum(1 for app in job_apps if app["stage"] not in {"Rejected", "Hired"})
        job["hire_count"] = sum(1 for app in job_apps if app["stage"] == "Hired")
        job["days_open"] = int(job["days_open"] or 0)

    def stage_count(stage: str) -> int:
        return sum(1 for app in applications if app["stage"] == stage)

    payload = {
        "jobs": jobs,
        "candidates": candidates,
        "metrics": {
            "open_roles": sum(1 for job in jobs if job["status"] == "Open"),
            "talent_pool": len(candidates),
            "active_interviews": sum(1 for app in applications if app["stage"] in ACTIVE_STAGES),
            "offers_hired": sum(1 for app in applications if app["stage"] in {"Offer", "Hired"}),
            "silver_medalists": sum(1 for candidate in candidates if candidate["pool_status"] == "Silver Medalist - Reach Out Later"),
            "applications_by_stage": [{"stage": stage, "count": stage_count(stage)} for stage in STAGES],
            "pipeline_by_job": [
                {
                    "job_id": job["id"],
                    "title": job["title"],
                    "count": job["applicant_count"],
                    "active": job["active_count"],
                }
                for job in jobs
            ],
            "pipeline_by_source": [
                {"source": source, "count": sum(1 for app in applications if app["source"] == source)}
                for source in SOURCES
            ],
            "job_health": [
                {
                    "id": job["id"],
                    "title": job["title"],
                    "department": job["department"],
                    "status": job["status"],
                    "days_open": job["days_open"],
                    "applicant_count": job["applicant_count"],
                    "active_count": job["active_count"],
                    "hire_count": job["hire_count"],
                    "hiring_manager": job["hiring_manager"],
                    "salary_range": job["salary_range"],
                    "opened_date": job["opened_date"],
                }
                for job in jobs
            ],
        },
        "enums": {
            "stages": list(STAGES),
            "sources": list(SOURCES),
            "offer_statuses": list(OFFER_STATUSES),
            "pool_statuses": list(POOL_STATUSES),
            "job_statuses": list(JOB_STATUSES),
            "employment_types": list(EMPLOYMENT_TYPES),
            "evaluator_types": list(EVALUATOR_TYPES),
            "recommendations": list(RECOMMENDATIONS),
            "note_types": list(NOTE_TYPES),
            "task_categories": list(TASK_CATEGORIES),
            "task_statuses": list(TASK_STATUSES),
            "actors": [
                {"value": "Courtney Fabiano", "label": "Courtney Fabiano (HR)"},
                {"value": "Alana Payne", "label": "Alana Payne (HR)"},
                {"value": "Ashlee Jack", "label": "Ashlee Jack (Exec)"},
                {"value": "David Hogg", "label": "David Hogg (Dev Admin)"},
            ],
        },
        "generated_at": datetime.now().astimezone().isoformat(),
    }
    return jsonable(payload)


def require_candidate(conn, candidate_id: int) -> dict:
    candidate = one(
        conn,
        "SELECT * FROM candidates WHERE id = :id",
        {"id": candidate_id},
    )
    if not candidate:
        raise HTTPException(status_code=404, detail="Candidate not found")
    return candidate


def require_application(conn, application_id: int) -> dict:
    application = one(conn, "SELECT * FROM applications WHERE id = :id", {"id": application_id})
    if not application:
        raise HTTPException(status_code=404, detail="Application not found")
    return application


def validate_candidate_values(data: dict) -> None:
    if "full_name" in data and not str(data["full_name"]).strip():
        raise HTTPException(status_code=422, detail="Name is required")
    if "email" in data:
        data["email"] = ensure_email(str(data["email"]))
    if "pool_status" in data and data["pool_status"] is not None:
        ensure_choice(data["pool_status"], POOL_STATUSES, "pool status")


def validate_application_values(data: dict) -> None:
    if "stage" in data and data["stage"] is not None:
        ensure_choice(data["stage"], STAGES, "stage")
    if "source" in data and data["source"] is not None:
        ensure_choice(data["source"], SOURCES, "source")
    if "offer_status" in data and data["offer_status"] is not None:
        ensure_choice(data["offer_status"], OFFER_STATUSES, "offer status")
    if "expected_salary" in data and data["expected_salary"] is not None and int(data["expected_salary"]) < 0:
        raise HTTPException(status_code=422, detail="Expected salary cannot be negative")
    if "disposition_reason" in data and data["disposition_reason"] and len(data["disposition_reason"]) > 150:
        raise HTTPException(status_code=422, detail="Disposition reason is too long")


def validate_job_values(data: dict) -> None:
    if "title" in data and not str(data["title"]).strip():
        raise HTTPException(status_code=422, detail="Job title is required")
    if "department" in data and not str(data["department"]).strip():
        raise HTTPException(status_code=422, detail="Department is required")
    if "status" in data and data["status"] is not None:
        ensure_choice(data["status"], JOB_STATUSES, "job status")
    if "employment_type" in data and data["employment_type"]:
        ensure_choice(data["employment_type"], EMPLOYMENT_TYPES, "employment type")


def email_taken(conn, email: str, ignore_id: int | None = None) -> bool:
    row = conn.execute(
        text(
            """
            SELECT id FROM candidates
            WHERE lower(email) = lower(:email)
              AND (:ignore_id IS NULL OR id <> :ignore_id)
            """
        ),
        {"email": email, "ignore_id": ignore_id},
    ).first()
    return row is not None


@app.get("/api/health")
def health():
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"ok": True, "service": "arvaya-recruiting-hub"}


@app.get("/api/state")
def get_state():
    with engine.connect() as conn:
        return state_payload(conn)


@app.post("/api/jobs", status_code=201)
def create_job(body: JobWrite):
    data, _actor = payload_actor(body)
    validate_job_values(data)
    opened = data.get("opened_date") or date.today()
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO jobs (
                    title, department, location, employment_type, salary_range,
                    hiring_manager, target_keywords, posting_body, status, opened_date
                ) VALUES (
                    :title, :department, :location, :employment_type, :salary_range,
                    :hiring_manager, :target_keywords, :posting_body, :status, :opened_date
                )
                """
            ),
            {
                "title": data["title"].strip(),
                "department": data["department"].strip(),
                "location": (data.get("location") or "Charleston, SC / Remote").strip(),
                "employment_type": data.get("employment_type") or "Full-Time",
                "salary_range": (data.get("salary_range") or "").strip(),
                "hiring_manager": (data.get("hiring_manager") or "").strip(),
                "target_keywords": (data.get("target_keywords") or "").strip(),
                "posting_body": (data.get("posting_body") or "").strip(),
                "status": data.get("status") or "Open",
                "opened_date": opened,
            },
        )
        return state_payload(conn)


@app.patch("/api/jobs/{job_id}")
def patch_job(job_id: int, body: JobPatch):
    data, _actor = payload_actor(body)
    validate_job_values(data)
    with engine.begin() as conn:
        existing = one(conn, "SELECT * FROM jobs WHERE id = :id", {"id": job_id})
        if not existing:
            raise HTTPException(status_code=404, detail="Job not found")
        changes = field_changes(existing, data, JOB_FIELDS)
        if any(field == "opened_date" and new is None for field, _old, new in changes):
            raise HTTPException(status_code=422, detail="Opened date is required")
        update_fields(conn, "jobs", job_id, changes, touch_updated=False)
        return state_payload(conn)


@app.post("/api/candidates", status_code=201)
def create_candidate(body: CandidateCreate):
    data, actor = payload_actor(body)
    validate_candidate_values(data)
    job_id = data.get("job_id")
    source = data.get("source") or "Shared Inbox (recruiting@)"
    stage = data.get("stage") or "Inbound"
    expected_salary = int(data.get("expected_salary") or 0)
    ensure_choice(data.get("pool_status") or "Active", POOL_STATUSES, "pool status")
    ensure_choice(source, SOURCES, "source")
    ensure_choice(stage, STAGES, "stage")
    with engine.begin() as conn:
        if email_taken(conn, data["email"]):
            raise HTTPException(status_code=409, detail="A candidate with that email already exists")
        if job_id:
            job = one(conn, "SELECT id, title FROM jobs WHERE id = :id", {"id": job_id})
            if not job:
                raise HTTPException(status_code=404, detail="Job not found")
        else:
            job = None
        box_folder_id = next_box_folder_id(conn)
        candidate_id = conn.execute(
            text(
                """
                INSERT INTO candidates (
                    full_name, email, phone, location, linkedin_url, current_title,
                    current_company, skills_tags, resume_summary, pool_status,
                    box_folder_id, box_sync_status
                ) VALUES (
                    :full_name, :email, :phone, :location, :linkedin_url, :current_title,
                    :current_company, :skills_tags, :resume_summary, :pool_status,
                    :box_folder_id, 'Placeholder Linked'
                ) RETURNING id
                """
            ),
            {
                "full_name": data["full_name"].strip(),
                "email": data["email"],
                "phone": (data.get("phone") or "").strip(),
                "location": (data.get("location") or "").strip(),
                "linkedin_url": (data.get("linkedin_url") or "").strip(),
                "current_title": (data.get("current_title") or "").strip(),
                "current_company": (data.get("current_company") or "").strip(),
                "skills_tags": (data.get("skills_tags") or "").strip(),
                "resume_summary": (data.get("resume_summary") or "").strip(),
                "pool_status": data.get("pool_status") or "Active",
                "box_folder_id": box_folder_id,
            },
        ).scalar_one()
        log_activity(
            conn,
            int(candidate_id),
            actor,
            "Profile Updated",
            f"Created candidate profile for {data['full_name'].strip()}",
            field_name="full_name",
            old_value="",
            new_value=data["full_name"].strip(),
        )
        if job:
            application_id = conn.execute(
                text(
                    """
                    INSERT INTO applications (
                        candidate_id, job_id, stage, source, expected_salary
                    ) VALUES (
                        :candidate_id, :job_id, :stage, :source, :expected_salary
                    ) RETURNING id
                    """
                ),
                {
                    "candidate_id": int(candidate_id),
                    "job_id": job["id"],
                    "stage": stage,
                    "source": source,
                    "expected_salary": expected_salary,
                },
            ).scalar_one()
            log_activity(
                conn,
                int(candidate_id),
                actor,
                "Applied to Job",
                f"Applied to {job['title']}",
                application_id=int(application_id),
                field_name="job",
                new_value=job["title"],
            )
            if stage in {"Offer", "Hired"}:
                created = require_application(conn, int(application_id))
                maybe_seed_onboarding(conn, created, actor, stage)
                if stage == "Hired":
                    maybe_mark_hired(conn, int(candidate_id), actor, int(application_id))
        return state_payload(conn)


@app.patch("/api/candidates/{candidate_id}")
def patch_candidate(candidate_id: int, body: CandidatePatch):
    data, actor = payload_actor(body)
    validate_candidate_values(data)
    with engine.begin() as conn:
        existing = require_candidate(conn, candidate_id)
        if "email" in data and email_taken(conn, data["email"], ignore_id=candidate_id):
            raise HTTPException(status_code=409, detail="A candidate with that email already exists")
        changes = field_changes(existing, data, CANDIDATE_FIELDS)
        update_fields(conn, "candidates", candidate_id, changes, touch_updated=True)
        for field, old, new in changes:
            log_field_change(conn, candidate_id, actor, "Profile Updated", None, field, old, new)
        return state_payload(conn)


@app.post("/api/candidates/{candidate_id}/resume", status_code=201)
async def upload_resume(
    candidate_id: int,
    file: UploadFile = File(...),
    actor: str = Form("Courtney Fabiano"),
    resume_summary: str | None = Form(None),
):
    original = Path(file.filename or "resume").name
    extension = Path(original).suffix.lower()
    if extension not in RESUME_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Upload a PDF, DOC, DOCX, or TXT resume")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="That resume file is empty")
    if len(content) > MAX_RESUME_BYTES:
        raise HTTPException(status_code=413, detail="Resume must be 10 MB or smaller")
    stem = re.sub(r"[^A-Za-z0-9_-]", "_", Path(original).stem)[:80] or "resume"
    stored = f"{candidate_id}_{int(time.time())}_{stem}{extension}"
    destination = RESUME_DIR / stored
    actor = actor_name(actor)
    with engine.begin() as conn:
        existing = require_candidate(conn, candidate_id)
        RESUME_DIR.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(content)
        conn.execute(
            text(
                """
                UPDATE candidates
                SET resume_filename = :resume_filename,
                    box_sync_status = 'Mirrored to Box Folder',
                    updated_at = NOW()
                WHERE id = :id
                """
            ),
            {"resume_filename": stored, "id": candidate_id},
        )
        log_field_change(
            conn,
            candidate_id,
            actor,
            "Resume Uploaded",
            None,
            "resume_filename",
            existing.get("resume_filename") or "",
            stored,
            summary=f"Resume uploaded ({original})",
        )
        old_sync = existing.get("box_sync_status") or ""
        if old_sync != "Mirrored to Box Folder":
            log_field_change(
                conn,
                candidate_id,
                actor,
                "Profile Updated",
                None,
                "box_sync_status",
                old_sync,
                "Mirrored to Box Folder",
                summary=f"Resume mirrored to locked Box folder {existing.get('box_folder_id') or ''}".strip(),
            )
        if resume_summary is not None:
            new_summary = resume_summary.strip()
            old_summary = existing.get("resume_summary") or ""
            if new_summary != old_summary:
                conn.execute(
                    text("UPDATE candidates SET resume_summary = :resume_summary, updated_at = NOW() WHERE id = :id"),
                    {"resume_summary": new_summary, "id": candidate_id},
                )
                log_field_change(conn, candidate_id, actor, "Profile Updated", None, "resume_summary", old_summary, new_summary)
        return state_payload(conn)


@app.get("/api/resumes/{filename}")
def download_resume(filename: str):
    if not re.fullmatch(r"[A-Za-z0-9._-]+", filename):
        raise HTTPException(status_code=400, detail="Invalid filename")
    root = RESUME_DIR.resolve()
    path = (root / filename).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise HTTPException(status_code=404, detail="Resume not found")
    extension = path.suffix.lower()
    disposition = "inline" if extension in {".pdf", ".txt"} else "attachment"
    return FileResponse(
        path,
        media_type=RESUME_MEDIA_TYPES.get(extension, "application/octet-stream"),
        filename=filename,
        content_disposition_type=disposition,
    )


@app.post("/api/applications", status_code=201)
def create_application(body: ApplicationCreate):
    data, actor = payload_actor(body)
    validate_application_values(data)
    with engine.begin() as conn:
        candidate = require_candidate(conn, int(data["candidate_id"]))
        job = one(conn, "SELECT id, title FROM jobs WHERE id = :id", {"id": data["job_id"]})
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        duplicate = one(
            conn,
            """
            SELECT id FROM applications
            WHERE candidate_id = :candidate_id AND job_id = :job_id
            """,
            {"candidate_id": candidate["id"], "job_id": job["id"]},
        )
        if duplicate:
            raise HTTPException(status_code=409, detail="This candidate is already linked to that job")
        stage = data.get("stage") or "Inbound"
        source = data.get("source") or "Internal Re-Match"
        application_id = conn.execute(
            text(
                """
                INSERT INTO applications (
                    candidate_id, job_id, stage, source, expected_salary, disposition_reason
                ) VALUES (
                    :candidate_id, :job_id, :stage, :source, :expected_salary, :disposition_reason
                ) RETURNING id
                """
            ),
            {
                "candidate_id": candidate["id"],
                "job_id": job["id"],
                "stage": stage,
                "source": source,
                "expected_salary": int(data.get("expected_salary") or 0),
                "disposition_reason": (data.get("disposition_reason") or "").strip(),
            },
        ).scalar_one()
        log_activity(
            conn,
            candidate["id"],
            actor,
            "Applied to Job",
            f"Re-matched / Applied to {job['title']}",
            application_id=int(application_id),
            field_name="job",
            new_value=job["title"],
        )
        created = require_application(conn, int(application_id))
        maybe_seed_onboarding(conn, created, actor, stage)
        if stage == "Hired":
            maybe_mark_hired(conn, candidate["id"], actor, int(application_id))
        touch_candidate(conn, candidate["id"])
        return state_payload(conn)


@app.patch("/api/applications/{application_id}")
def patch_application(application_id: int, body: ApplicationPatch):
    data, actor = payload_actor(body)
    validate_application_values(data)
    with engine.begin() as conn:
        existing = require_application(conn, application_id)
        changes = field_changes(existing, data, APPLICATION_FIELDS)
        update_fields(conn, "applications", application_id, changes, touch_updated=True)
        for field, old, new in changes:
            log_field_change(
                conn,
                existing["candidate_id"],
                actor,
                application_action(field),
                application_id,
                field,
                old,
                new,
            )
        stage_change = next((item for item in changes if item[0] == "stage"), None)
        if stage_change:
            new_stage = str(stage_change[2])
            maybe_seed_onboarding(conn, existing, actor, new_stage)
            if new_stage == "Hired":
                maybe_mark_hired(conn, existing["candidate_id"], actor, application_id)
        if changes:
            touch_candidate(conn, existing["candidate_id"])
        return state_payload(conn)


@app.post("/api/applications/{application_id}/scorecards", status_code=201)
def create_scorecard(application_id: int, body: ScorecardCreate):
    data, actor = payload_actor(body)
    ensure_choice(data.get("evaluator_type") or "Human", EVALUATOR_TYPES, "evaluator type")
    ensure_choice(data["recommendation"], RECOMMENDATIONS, "recommendation")
    overall = round(
        (
            data["keyword_fit_score"]
            + data["role_competency_score"]
            + data["communication_score"]
            + data["culture_add_score"]
        )
        / 4,
        2,
    )
    with engine.begin() as conn:
        application = require_application(conn, application_id)
        conn.execute(
            text(
                """
                INSERT INTO scorecards (
                    application_id, candidate_id, evaluator_name, evaluator_type, interview_stage,
                    keyword_fit_score, role_competency_score, communication_score, culture_add_score,
                    overall_score, recommendation, strengths, concerns
                ) VALUES (
                    :application_id, :candidate_id, :evaluator_name, :evaluator_type, :interview_stage,
                    :keyword_fit_score, :role_competency_score, :communication_score, :culture_add_score,
                    :overall_score, :recommendation, :strengths, :concerns
                )
                """
            ),
            {
                "application_id": application["id"],
                "candidate_id": application["candidate_id"],
                "evaluator_name": actor,
                "evaluator_type": data.get("evaluator_type") or "Human",
                "interview_stage": data["interview_stage"].strip(),
                "keyword_fit_score": data["keyword_fit_score"],
                "role_competency_score": data["role_competency_score"],
                "communication_score": data["communication_score"],
                "culture_add_score": data["culture_add_score"],
                "overall_score": overall,
                "recommendation": data["recommendation"],
                "strengths": (data.get("strengths") or "").strip(),
                "concerns": (data.get("concerns") or "").strip(),
            },
        )
        log_activity(
            conn,
            application["candidate_id"],
            actor,
            "Scorecard Submitted",
            f"Scorecard submitted by {actor}: {data['recommendation']} ({overall:.2f})",
            application_id=application["id"],
            field_name="recommendation",
            new_value=data["recommendation"],
        )
        touch_candidate(conn, application["candidate_id"])
        return state_payload(conn)


@app.post("/api/candidates/{candidate_id}/notes", status_code=201)
def create_note(candidate_id: int, body: NoteCreate):
    data, actor = payload_actor(body)
    ensure_choice(data.get("note_type") or "Recruiting Note", NOTE_TYPES, "note type")
    body_text = data["body"].strip()
    if not body_text:
        raise HTTPException(status_code=422, detail="Note text is required")
    with engine.begin() as conn:
        require_candidate(conn, candidate_id)
        application_id = data.get("application_id")
        if application_id:
            application = require_application(conn, int(application_id))
            if application["candidate_id"] != candidate_id:
                raise HTTPException(status_code=400, detail="That application does not belong to this candidate")
        note_type = data.get("note_type") or "Recruiting Note"
        conn.execute(
            text(
                """
                INSERT INTO candidate_notes (
                    candidate_id, application_id, author_name, note_type, body
                ) VALUES (
                    :candidate_id, :application_id, :author_name, :note_type, :body
                )
                """
            ),
            {
                "candidate_id": candidate_id,
                "application_id": application_id,
                "author_name": actor,
                "note_type": note_type,
                "body": body_text,
            },
        )
        preview = body_text if len(body_text) <= 180 else body_text[:177] + "..."
        log_activity(
            conn,
            candidate_id,
            actor,
            "Note Added",
            f"Added {note_type}: {preview}",
            application_id=application_id,
            field_name="note_type",
            new_value=note_type,
        )
        touch_candidate(conn, candidate_id)
        return state_payload(conn)


@app.patch("/api/onboarding-tasks/{task_id}")
def patch_task(task_id: int, body: TaskPatch):
    data, actor = payload_actor(body)
    if "status" in data and data["status"] is not None:
        ensure_choice(data["status"], TASK_STATUSES, "task status")
    if "assignee" in data and data["assignee"] is not None and not str(data["assignee"]).strip():
        raise HTTPException(status_code=422, detail="Assignee is required")
    with engine.begin() as conn:
        existing = one(conn, "SELECT * FROM onboarding_tasks WHERE id = :id", {"id": task_id})
        if not existing:
            raise HTTPException(status_code=404, detail="Onboarding task not found")
        changes = field_changes(existing, data, TASK_FIELDS)
        update_fields(conn, "onboarding_tasks", task_id, changes, touch_updated=False)
        for field, old, new in changes:
            log_field_change(
                conn,
                existing["candidate_id"],
                actor,
                "Onboarding Updated",
                existing["application_id"],
                field,
                old,
                new,
                summary=f"{existing['task_title']}: {summary_for(field, old, new)}",
            )
        touch_candidate(conn, existing["candidate_id"])
        return state_payload(conn)


@app.get("/")
def index():
    if not INDEX_PATH.is_file():
        raise HTTPException(status_code=404, detail="index.html is missing")
    return FileResponse(INDEX_PATH, media_type="text/html", headers={"Cache-Control": "no-cache"})


@app.exception_handler(IntegrityError)
async def integrity_error(_request, _exc):
    return JSONResponse(status_code=409, content={"detail": "That record conflicts with an existing one"})
