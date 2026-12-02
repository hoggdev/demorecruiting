"""PostgreSQL engine, schema, and Arvaya demo seed data."""

from __future__ import annotations

import logging
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection, Engine

logger = logging.getLogger("arvaya.database")

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql+psycopg://arvaya:arvaya@localhost:5438/arvaya_recruiting",
)

ROOT = Path(__file__).resolve().parent
RESUME_DIR = ROOT / "uploads" / "resumes"

JOB_STATUSES = ("Open", "Draft", "On Hold", "Filled")
POOL_STATUSES = (
    "Active",
    "Silver Medalist - Reach Out Later",
    "Hired Employee",
    "Do Not Hire",
)
STAGES = (
    "Inbound",
    "Recruiter Screen",
    "HM Interview",
    "Final Round",
    "Offer",
    "Hired",
    "Rejected",
)
SOURCES = (
    "Shared Inbox (recruiting@)",
    "Website Careers Form",
    "LinkedIn Outreach",
    "Referral",
    "Internal Re-Match",
)
OFFER_STATUSES = (
    "Not Started",
    "Draft in Box",
    "Sent via Box Sign",
    "Signed",
    "Declined",
)
EVALUATOR_TYPES = ("Human", "AI Assistant")
RECOMMENDATIONS = ("Strong Yes", "Yes", "Hold / Future Role", "No")
NOTE_TYPES = (
    "Recruiting Note",
    "Interview Feedback",
    "Phone Screen",
    "Email Placeholder",
)
TASK_CATEGORIES = (
    "Box & Offer Docs",
    "IT & Systems",
    "HR & Payroll (HIPAA Isolated)",
    "Team Orientation",
)
TASK_STATUSES = ("Pending", "In Progress", "Completed")
ACTION_TYPES = (
    "Profile Updated",
    "Stage Changed",
    "Applied to Job",
    "Scorecard Submitted",
    "Note Added",
    "Resume Uploaded",
    "Offer Placeholder Triggered",
    "Onboarding Updated",
)
EMPLOYMENT_TYPES = ("Full-Time", "Part-Time", "Contract")

ONBOARDING_TEMPLATE = (
    {
        "category": "Box & Offer Docs",
        "task_title": "Box Offer Sign",
        "assignee": "Courtney Fabiano",
        "due_in_days": 2,
        "compliance_note": "Generate the offer from the locked Box template and capture the signature in Box Sign.",
    },
    {
        "category": "Box & Offer Docs",
        "task_title": "NDA in Box",
        "assignee": "Courtney Fabiano",
        "due_in_days": 3,
        "compliance_note": "Route the mutual NDA from the Box legal folder. Keep the executed copy in the candidate folder.",
    },
    {
        "category": "HR & Payroll (HIPAA Isolated)",
        "task_title": "QuickBooks/Benefits HIPAA pointer",
        "assignee": "Alana Payne",
        "due_in_days": 5,
        "compliance_note": "Metadata pointer only. Benefits and payroll stay in the locked HR Box folder. No PHI in the ATS.",
    },
    {
        "category": "IT & Systems",
        "task_title": "Email & Monday/ERP Provisioning",
        "assignee": "David Hogg",
        "due_in_days": 7,
        "compliance_note": "Provision mailbox, Monday.com, and ERP access. Record the ticket id, never credentials.",
    },
    {
        "category": "IT & Systems",
        "task_title": "Laptop Setup",
        "assignee": "David Hogg",
        "due_in_days": 7,
        "compliance_note": "Image the laptop and confirm pickup or ship date with the hiring manager.",
    },
    {
        "category": "Team Orientation",
        "task_title": "Day-1 Orientation",
        "assignee": "Ashlee Jack",
        "due_in_days": 14,
        "compliance_note": "Cover team norms, client confidentiality, and the first-week plan.",
    },
)

engine: Engine = create_engine(DATABASE_URL, pool_pre_ping=True, future=True)


def _sql_list(values: tuple[str, ...]) -> str:
    return ", ".join("'" + value.replace("'", "''") + "'" for value in values)


def schema_statements() -> list[str]:
    return [
        f"""
        CREATE TABLE IF NOT EXISTS jobs (
            id SERIAL PRIMARY KEY,
            title VARCHAR(150) NOT NULL,
            department VARCHAR(100) NOT NULL,
            location VARCHAR(100) NOT NULL DEFAULT 'Charleston, SC / Remote',
            employment_type VARCHAR(50) NOT NULL DEFAULT 'Full-Time',
            salary_range VARCHAR(80) NOT NULL DEFAULT '',
            hiring_manager VARCHAR(120) NOT NULL DEFAULT '',
            target_keywords TEXT NOT NULL DEFAULT '',
            posting_body TEXT NOT NULL DEFAULT '',
            status VARCHAR(40) NOT NULL DEFAULT 'Open',
            opened_date DATE NOT NULL DEFAULT CURRENT_DATE,
            CONSTRAINT jobs_status_check CHECK (status IN ({_sql_list(JOB_STATUSES)}))
        )
        """,
        f"""
        CREATE TABLE IF NOT EXISTS candidates (
            id SERIAL PRIMARY KEY,
            full_name VARCHAR(150) NOT NULL,
            email VARCHAR(150) NOT NULL UNIQUE,
            phone VARCHAR(50) NOT NULL DEFAULT '',
            location VARCHAR(100) NOT NULL DEFAULT '',
            linkedin_url VARCHAR(255) NOT NULL DEFAULT '',
            current_title VARCHAR(150) NOT NULL DEFAULT '',
            current_company VARCHAR(150) NOT NULL DEFAULT '',
            skills_tags TEXT NOT NULL DEFAULT '',
            resume_filename VARCHAR(255) NOT NULL DEFAULT '',
            resume_summary TEXT NOT NULL DEFAULT '',
            pool_status VARCHAR(50) NOT NULL DEFAULT 'Active',
            box_folder_id VARCHAR(100) NOT NULL DEFAULT '',
            box_sync_status VARCHAR(50) NOT NULL DEFAULT 'Placeholder Linked',
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT candidates_pool_status_check CHECK (pool_status IN ({_sql_list(POOL_STATUSES)}))
        )
        """,
        f"""
        CREATE TABLE IF NOT EXISTS applications (
            id SERIAL PRIMARY KEY,
            candidate_id INT NOT NULL REFERENCES candidates(id) ON DELETE CASCADE,
            job_id INT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
            stage VARCHAR(50) NOT NULL DEFAULT 'Inbound',
            source VARCHAR(60) NOT NULL DEFAULT 'Shared Inbox (recruiting@)',
            expected_salary INT NOT NULL DEFAULT 0,
            agreed_start_date DATE NULL,
            offer_status VARCHAR(50) NOT NULL DEFAULT 'Not Started',
            disposition_reason VARCHAR(150) NOT NULL DEFAULT '',
            applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT applications_candidate_job_unique UNIQUE (candidate_id, job_id),
            CONSTRAINT applications_stage_check CHECK (stage IN ({_sql_list(STAGES)})),
            CONSTRAINT applications_source_check CHECK (source IN ({_sql_list(SOURCES)})),
            CONSTRAINT applications_offer_status_check CHECK (offer_status IN ({_sql_list(OFFER_STATUSES)}))
        )
        """,
        f"""
        CREATE TABLE IF NOT EXISTS scorecards (
            id SERIAL PRIMARY KEY,
            application_id INT NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
            candidate_id INT NOT NULL REFERENCES candidates(id) ON DELETE CASCADE,
            evaluator_name VARCHAR(120) NOT NULL,
            evaluator_type VARCHAR(30) NOT NULL DEFAULT 'Human',
            interview_stage VARCHAR(80) NOT NULL,
            keyword_fit_score INT NOT NULL CHECK (keyword_fit_score BETWEEN 1 AND 5),
            role_competency_score INT NOT NULL CHECK (role_competency_score BETWEEN 1 AND 5),
            communication_score INT NOT NULL CHECK (communication_score BETWEEN 1 AND 5),
            culture_add_score INT NOT NULL CHECK (culture_add_score BETWEEN 1 AND 5),
            overall_score NUMERIC(3,2) NOT NULL,
            recommendation VARCHAR(40) NOT NULL,
            strengths TEXT NOT NULL DEFAULT '',
            concerns TEXT NOT NULL DEFAULT '',
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT scorecards_evaluator_type_check CHECK (evaluator_type IN ({_sql_list(EVALUATOR_TYPES)})),
            CONSTRAINT scorecards_recommendation_check CHECK (recommendation IN ({_sql_list(RECOMMENDATIONS)}))
        )
        """,
        f"""
        CREATE TABLE IF NOT EXISTS candidate_notes (
            id SERIAL PRIMARY KEY,
            candidate_id INT NOT NULL REFERENCES candidates(id) ON DELETE CASCADE,
            application_id INT NULL REFERENCES applications(id) ON DELETE SET NULL,
            author_name VARCHAR(120) NOT NULL,
            note_type VARCHAR(50) NOT NULL DEFAULT 'Recruiting Note',
            body TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT candidate_notes_type_check CHECK (note_type IN ({_sql_list(NOTE_TYPES)}))
        )
        """,
        f"""
        CREATE TABLE IF NOT EXISTS onboarding_tasks (
            id SERIAL PRIMARY KEY,
            application_id INT NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
            candidate_id INT NOT NULL REFERENCES candidates(id) ON DELETE CASCADE,
            category VARCHAR(60) NOT NULL,
            task_title VARCHAR(200) NOT NULL,
            assignee VARCHAR(120) NOT NULL DEFAULT 'Courtney Fabiano',
            due_date DATE NULL,
            status VARCHAR(40) NOT NULL DEFAULT 'Pending',
            compliance_note VARCHAR(255) NOT NULL DEFAULT '',
            CONSTRAINT onboarding_tasks_category_check CHECK (category IN ({_sql_list(TASK_CATEGORIES)})),
            CONSTRAINT onboarding_tasks_status_check CHECK (status IN ({_sql_list(TASK_STATUSES)}))
        )
        """,
        f"""
        CREATE TABLE IF NOT EXISTS activity_logs (
            id SERIAL PRIMARY KEY,
            candidate_id INT NOT NULL REFERENCES candidates(id) ON DELETE CASCADE,
            application_id INT NULL REFERENCES applications(id) ON DELETE SET NULL,
            actor VARCHAR(120) NOT NULL DEFAULT 'Courtney Fabiano',
            action_type VARCHAR(60) NOT NULL,
            field_name VARCHAR(100) NOT NULL DEFAULT '',
            old_value TEXT NOT NULL DEFAULT '',
            new_value TEXT NOT NULL DEFAULT '',
            summary TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT activity_logs_action_type_check CHECK (action_type IN ({_sql_list(ACTION_TYPES)}))
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_applications_candidate ON applications (candidate_id)",
        "CREATE INDEX IF NOT EXISTS idx_applications_job ON applications (job_id)",
        "CREATE INDEX IF NOT EXISTS idx_scorecards_application ON scorecards (application_id)",
        "CREATE INDEX IF NOT EXISTS idx_scorecards_candidate ON scorecards (candidate_id)",
        "CREATE INDEX IF NOT EXISTS idx_notes_candidate ON candidate_notes (candidate_id)",
        "CREATE INDEX IF NOT EXISTS idx_tasks_application ON onboarding_tasks (application_id)",
        "CREATE INDEX IF NOT EXISTS idx_activity_candidate ON activity_logs (candidate_id, created_at DESC)",
        "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS posting_body TEXT NOT NULL DEFAULT ''",
    ]


def wait_for_db(retries: int = 30, delay: float = 2.0) -> None:
    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            logger.info("Database connection ready")
            return
        except Exception as exc:  # noqa: BLE001 - startup should report the driver error
            last_error = exc
            logger.warning("Waiting for database (attempt %s/%s): %s", attempt, retries, exc)
            time.sleep(delay)
    raise RuntimeError(f"Database not available after {retries} attempts: {last_error}")


POSTING_BODIES = {
    "Executive Assistant": (
        "Arvaya is hiring an Executive Assistant, Charleston / hybrid, to protect leadership focus time. "
        "The posting covers calendar management, travel coordination, confidential materials, and stakeholder "
        "follow-up in Microsoft 365 and Slack. Hiring manager: Ashlee Jack."
    ),
    "Solutions Architect": (
        "Solutions Architect for client delivery. The work is discovery, stakeholder workshops, target-state "
        "system design, Salesforce, and API integration. Hiring manager: David Hogg."
    ),
    "Workflow Automation Engineer": (
        "Workflow Automation Engineer who ships n8n, Zapier, and Python. The posting is for webhook design, "
        "API handoffs, and process automation a client admin can run. Hiring manager: David Hogg."
    ),
    "Client Delivery PM": (
        "Client Delivery PM owns project management, client communication, status reporting, and timeline "
        "recovery. Monday.com is the system of record. Hiring manager: Alana Payne."
    ),
}


def rename_internal_names(conn: Connection) -> None:
    """Rewrite legacy internal names on databases created before the rename."""
    replacements = (("Elena", "Alana Payne"), ("Ashley", "Ashlee Jack"))
    statements = (
        "UPDATE jobs SET hiring_manager = REPLACE(hiring_manager, :old, :new) WHERE hiring_manager LIKE '%' || :old || '%'",
        "UPDATE jobs SET posting_body = REPLACE(posting_body, :old, :new) WHERE posting_body LIKE '%' || :old || '%'",
        "UPDATE scorecards SET evaluator_name = REPLACE(evaluator_name, :old, :new) WHERE evaluator_name LIKE '%' || :old || '%'",
        "UPDATE scorecards SET strengths = REPLACE(strengths, :old, :new) WHERE strengths LIKE '%' || :old || '%'",
        "UPDATE scorecards SET concerns = REPLACE(concerns, :old, :new) WHERE concerns LIKE '%' || :old || '%'",
        "UPDATE candidate_notes SET author_name = REPLACE(author_name, :old, :new) WHERE author_name LIKE '%' || :old || '%'",
        "UPDATE candidate_notes SET body = REPLACE(body, :old, :new) WHERE body LIKE '%' || :old || '%'",
        "UPDATE onboarding_tasks SET assignee = REPLACE(assignee, :old, :new) WHERE assignee LIKE '%' || :old || '%'",
        "UPDATE activity_logs SET actor = REPLACE(actor, :old, :new) WHERE actor LIKE '%' || :old || '%'",
        "UPDATE activity_logs SET summary = REPLACE(summary, :old, :new) WHERE summary LIKE '%' || :old || '%'",
        "UPDATE activity_logs SET old_value = REPLACE(old_value, :old, :new) WHERE old_value LIKE '%' || :old || '%'",
        "UPDATE activity_logs SET new_value = REPLACE(new_value, :old, :new) WHERE new_value LIKE '%' || :old || '%'",
    )
    for old, new in replacements:
        for statement in statements:
            conn.execute(text(statement), {"old": old, "new": new})


def backfill_posting_bodies(conn: Connection) -> None:
    for title, body in POSTING_BODIES.items():
        conn.execute(
            text(
                """
                UPDATE jobs
                SET posting_body = :body
                WHERE title = :title AND posting_body = ''
                """
            ),
            {"title": title, "body": body},
        )


def _insert(conn: Connection, sql: str, params: dict) -> int:
    return int(conn.execute(text(sql), params).scalar_one())


def seed(conn: Connection) -> None:
    now = datetime.now(timezone.utc)

    def ago(**kwargs: int) -> datetime:
        return now - timedelta(**kwargs)

    def add_job(title, department, salary_range, hiring_manager, target_keywords, opened_days) -> int:
        return _insert(
            conn,
            """
            INSERT INTO jobs (
                title, department, location, employment_type, salary_range,
                hiring_manager, target_keywords, posting_body, status, opened_date
            ) VALUES (
                :title, :department, 'Charleston, SC / Remote', 'Full-Time', :salary_range,
                :hiring_manager, :target_keywords, :posting_body, 'Open', :opened_date
            ) RETURNING id
            """,
            {
                "title": title,
                "department": department,
                "salary_range": salary_range,
                "hiring_manager": hiring_manager,
                "target_keywords": target_keywords,
                "posting_body": POSTING_BODIES.get(title, ""),
                "opened_date": (now - timedelta(days=opened_days)).date(),
            },
        )

    def add_candidate(**params) -> int:
        return _insert(
            conn,
            """
            INSERT INTO candidates (
                full_name, email, phone, location, linkedin_url, current_title,
                current_company, skills_tags, resume_filename, resume_summary,
                pool_status, box_folder_id, box_sync_status, created_at, updated_at
            ) VALUES (
                :full_name, :email, :phone, :location, :linkedin_url, :current_title,
                :current_company, :skills_tags, :resume_filename, :resume_summary,
                :pool_status, :box_folder_id, :box_sync_status, :created_at, :updated_at
            ) RETURNING id
            """,
            params,
        )

    def add_application(**params) -> int:
        return _insert(
            conn,
            """
            INSERT INTO applications (
                candidate_id, job_id, stage, source, expected_salary, agreed_start_date,
                offer_status, disposition_reason, applied_at, updated_at
            ) VALUES (
                :candidate_id, :job_id, :stage, :source, :expected_salary, :agreed_start_date,
                :offer_status, :disposition_reason, :applied_at, :updated_at
            ) RETURNING id
            """,
            params,
        )

    def add_score(**params) -> None:
        scores = (
            params["keyword_fit_score"]
            + params["role_competency_score"]
            + params["communication_score"]
            + params["culture_add_score"]
        )
        params = {**params, "overall_score": round(scores / 4, 2)}
        conn.execute(
            text(
                """
                INSERT INTO scorecards (
                    application_id, candidate_id, evaluator_name, evaluator_type, interview_stage,
                    keyword_fit_score, role_competency_score, communication_score, culture_add_score,
                    overall_score, recommendation, strengths, concerns, created_at
                ) VALUES (
                    :application_id, :candidate_id, :evaluator_name, :evaluator_type, :interview_stage,
                    :keyword_fit_score, :role_competency_score, :communication_score, :culture_add_score,
                    :overall_score, :recommendation, :strengths, :concerns, :created_at
                )
                """
            ),
            params,
        )

    def add_note(**params) -> None:
        conn.execute(
            text(
                """
                INSERT INTO candidate_notes (
                    candidate_id, application_id, author_name, note_type, body, created_at
                ) VALUES (
                    :candidate_id, :application_id, :author_name, :note_type, :body, :created_at
                )
                """
            ),
            params,
        )

    def add_task(**params) -> None:
        note = params.get("compliance_note", "")
        if len(note) > 255:
            raise ValueError(f"Compliance note too long ({len(note)})")
        conn.execute(
            text(
                """
                INSERT INTO onboarding_tasks (
                    application_id, candidate_id, category, task_title, assignee,
                    due_date, status, compliance_note
                ) VALUES (
                    :application_id, :candidate_id, :category, :task_title, :assignee,
                    :due_date, :status, :compliance_note
                )
                """
            ),
            params,
        )

    def add_log(**params) -> None:
        params.setdefault("application_id", None)
        params.setdefault("field_name", "")
        params.setdefault("old_value", "")
        params.setdefault("new_value", "")
        params.setdefault("actor", "Courtney Fabiano")
        if "when" in params:
            params["created_at"] = params.pop("when")
        conn.execute(
            text(
                """
                INSERT INTO activity_logs (
                    candidate_id, application_id, actor, action_type, field_name,
                    old_value, new_value, summary, created_at
                ) VALUES (
                    :candidate_id, :application_id, :actor, :action_type, :field_name,
                    :old_value, :new_value, :summary, :created_at
                )
                """
            ),
            params,
        )

    ea = add_job(
        "Executive Assistant",
        "Executive Operations",
        "$65,000 – $80,000",
        "Ashlee Jack",
        "calendar management, executive support, travel coordination, Microsoft 365, Slack, confidential, stakeholder",
        58,
    )
    sa = add_job(
        "Solutions Architect",
        "Technology",
        "$140,000 – $170,000",
        "David Hogg",
        "Salesforce, system design, API integration, discovery, stakeholder workshops, architecture",
        46,
    )
    wae = add_job(
        "Workflow Automation Engineer",
        "Automation",
        "$110,000 – $135,000",
        "David Hogg",
        "n8n, Zapier, Python, Monday.com, API, webhooks, process automation",
        33,
    )
    pm = add_job(
        "Client Delivery PM",
        "Client Delivery",
        "$95,000 – $120,000",
        "Alana Payne",
        "project management, client communication, status reporting, Monday.com, stakeholder, timeline",
        19,
    )

    maya_summary = (
        "Client-facing consultant with eight years turning discovery workshops into delivery plans. "
        "Strong stakeholder communication, status reporting, and Monday.com hygiene. Exposure to "
        "Salesforce administration without deep system design. Known for calm executive communication "
        "and timeline ownership."
    )
    jordan_summary = (
        "Automation engineer shipping n8n and Python integrations against Monday.com and internal ERPs. "
        "Designs webhook-driven handoffs, API retries, and lightweight data transforms. Comfortable "
        "pairing with architects; less depth in enterprise Salesforce program leadership."
    )
    priya_summary = (
        "Executive assistant to a managing partner. Calendar management across time zones, travel "
        "coordination, confidential board materials, Microsoft 365, and Slack. Protects focus time "
        "and anticipates stakeholder needs."
    )
    marcus_summary = (
        "Workflow engineer with production Zapier, n8n, and Python experience. Built API integrations "
        "for onboarding and billing operations. Writes runbooks and hands systems to client teams."
    )
    sofia_summary = (
        "Solutions architect focused on discovery, stakeholder workshops, API integration, and "
        "target-state system design. Recently led a Salesforce-to-ERP bridge for a regional services firm."
    )
    james_summary = (
        "Delivery lead who runs client communication, status reporting, and timeline recovery. "
        "Monday.com power user. Former consultant who is comfortable with messy rollouts and "
        "project management under a live client."
    )
    hannah_summary = (
        "Coordinator moving toward executive support. Solid Microsoft 365, calendar management, and "
        "travel coordination. Building range with confidential stakeholder communication."
    )
    noah_summary = (
        "Integration developer working in Python and n8n. Hands-on with webhooks, API authentication, "
        "and process automation for operations teams. Looking for a client-facing build role."
    )

    maya = add_candidate(
        full_name="Maya Chen",
        email="maya.chen@example.com",
        phone="(843) 555-0142",
        location="Charleston, SC",
        linkedin_url="https://www.linkedin.com/in/demo-maya-chen",
        current_title="Senior Solutions Consultant",
        current_company="Coastal Digital",
        skills_tags="client communication, status reporting, Monday.com, stakeholder workshops, Salesforce, timeline",
        resume_filename="seed_maya_chen.txt",
        resume_summary=maya_summary,
        pool_status="Silver Medalist - Reach Out Later",
        box_folder_id="BOX-CAND-1001",
        box_sync_status="Placeholder Linked",
        created_at=ago(days=41),
        updated_at=ago(days=2),
    )
    jordan = add_candidate(
        full_name="Jordan Hale",
        email="jordan.hale@example.com",
        phone="(843) 555-0177",
        location="Remote — Atlanta, GA",
        linkedin_url="https://www.linkedin.com/in/demo-jordan-hale",
        current_title="Workflow Engineer",
        current_company="Harborline Systems",
        skills_tags="n8n, Python, webhooks, API, Monday.com, Zapier, process automation",
        resume_filename="seed_jordan_hale.txt",
        resume_summary=jordan_summary,
        pool_status="Active",
        box_folder_id="BOX-CAND-1002",
        box_sync_status="Placeholder Linked",
        created_at=ago(days=27),
        updated_at=ago(days=1),
    )
    priya = add_candidate(
        full_name="Priya Nair",
        email="priya.nair@example.com",
        phone="(843) 555-0118",
        location="Mount Pleasant, SC",
        linkedin_url="https://www.linkedin.com/in/demo-priya-nair",
        current_title="Executive Assistant",
        current_company="Palmetto Advisory",
        skills_tags="calendar management, executive support, travel coordination, Microsoft 365, Slack, confidential",
        resume_filename="seed_priya_nair.txt",
        resume_summary=priya_summary,
        pool_status="Hired Employee",
        box_folder_id="BOX-CAND-1003",
        box_sync_status="Mirrored to Box Folder",
        created_at=ago(days=54),
        updated_at=ago(days=1),
    )
    marcus = add_candidate(
        full_name="Marcus Webb",
        email="marcus.webb@example.com",
        phone="(843) 555-0194",
        location="Charlotte, NC",
        linkedin_url="https://www.linkedin.com/in/demo-marcus-webb",
        current_title="Automation Engineer",
        current_company="Blue Heron Labs",
        skills_tags="Zapier, n8n, Python, API, process automation, webhooks",
        resume_filename="seed_marcus_webb.txt",
        resume_summary=marcus_summary,
        pool_status="Active",
        box_folder_id="BOX-CAND-1004",
        box_sync_status="Mirrored to Box Folder",
        created_at=ago(days=29),
        updated_at=ago(hours=8),
    )
    sofia = add_candidate(
        full_name="Sofia Alvarez",
        email="sofia.alvarez@example.com",
        phone="(843) 555-0160",
        location="Charleston, SC",
        linkedin_url="https://www.linkedin.com/in/demo-sofia-alvarez",
        current_title="Solutions Architect",
        current_company="Meridian Works",
        skills_tags="Salesforce, system design, API integration, discovery, stakeholder workshops, architecture",
        resume_filename="seed_sofia_alvarez.txt",
        resume_summary=sofia_summary,
        pool_status="Active",
        box_folder_id="BOX-CAND-1005",
        box_sync_status="Placeholder Linked",
        created_at=ago(days=24),
        updated_at=ago(days=2),
    )
    james = add_candidate(
        full_name="James Okonkwo",
        email="james.okonkwo@example.com",
        phone="(843) 555-0133",
        location="Summerville, SC",
        linkedin_url="https://www.linkedin.com/in/demo-james-okonkwo",
        current_title="Client Delivery Lead",
        current_company="Oak & Pine Co.",
        skills_tags="project management, client communication, status reporting, Monday.com, timeline, stakeholder",
        resume_filename="seed_james_okonkwo.txt",
        resume_summary=james_summary,
        pool_status="Active",
        box_folder_id="BOX-CAND-1006",
        box_sync_status="Placeholder Linked",
        created_at=ago(days=11),
        updated_at=ago(days=1),
    )
    hannah = add_candidate(
        full_name="Hannah Brooks",
        email="hannah.brooks@example.com",
        phone="(843) 555-0186",
        location="Raleigh, NC",
        linkedin_url="https://www.linkedin.com/in/demo-hannah-brooks",
        current_title="Operations Coordinator",
        current_company="Lowcountry Health Partners",
        skills_tags="Microsoft 365, calendar management, travel coordination, executive support",
        resume_filename="seed_hannah_brooks.txt",
        resume_summary=hannah_summary,
        pool_status="Active",
        box_folder_id="BOX-CAND-1007",
        box_sync_status="Placeholder Linked",
        created_at=ago(days=3),
        updated_at=ago(days=3),
    )
    noah = add_candidate(
        full_name="Noah Kim",
        email="noah.kim@example.com",
        phone="(843) 555-0127",
        location="Charleston, SC",
        linkedin_url="https://www.linkedin.com/in/demo-noah-kim",
        current_title="Integration Developer",
        current_company="Signal North",
        skills_tags="Python, n8n, webhooks, API, process automation",
        resume_filename="seed_noah_kim.txt",
        resume_summary=noah_summary,
        pool_status="Active",
        box_folder_id="BOX-CAND-1008",
        box_sync_status="Placeholder Linked",
        created_at=ago(days=16),
        updated_at=ago(days=4),
    )

    maya_reason = "Great communicator, better suited for Client Delivery PM"
    if len(maya_reason) > 150:
        raise ValueError("Seed disposition reason exceeds 150 characters")

    maya_sa = add_application(
        candidate_id=maya,
        job_id=sa,
        stage="Rejected",
        source="LinkedIn Outreach",
        expected_salary=150000,
        agreed_start_date=None,
        offer_status="Not Started",
        disposition_reason=maya_reason,
        applied_at=ago(days=40),
        updated_at=ago(days=18),
    )
    maya_pm = add_application(
        candidate_id=maya,
        job_id=pm,
        stage="HM Interview",
        source="Internal Re-Match",
        expected_salary=108000,
        agreed_start_date=None,
        offer_status="Not Started",
        disposition_reason="",
        applied_at=ago(days=12),
        updated_at=ago(days=3),
    )
    jordan_wae = add_application(
        candidate_id=jordan,
        job_id=wae,
        stage="Final Round",
        source="LinkedIn Outreach",
        expected_salary=128000,
        agreed_start_date=None,
        offer_status="Not Started",
        disposition_reason="",
        applied_at=ago(days=26),
        updated_at=ago(days=2),
    )
    jordan_sa = add_application(
        candidate_id=jordan,
        job_id=sa,
        stage="Recruiter Screen",
        source="Internal Re-Match",
        expected_salary=145000,
        agreed_start_date=None,
        offer_status="Not Started",
        disposition_reason="",
        applied_at=ago(days=8),
        updated_at=ago(days=6),
    )
    priya_ea = add_application(
        candidate_id=priya,
        job_id=ea,
        stage="Hired",
        source="Referral",
        expected_salary=76000,
        agreed_start_date=(now - timedelta(days=12)).date(),
        offer_status="Signed",
        disposition_reason="",
        applied_at=ago(days=52),
        updated_at=ago(days=12),
    )
    marcus_wae = add_application(
        candidate_id=marcus,
        job_id=wae,
        stage="Offer",
        source="LinkedIn Outreach",
        expected_salary=130000,
        agreed_start_date=(now + timedelta(days=18)).date(),
        offer_status="Sent via Box Sign",
        disposition_reason="",
        applied_at=ago(days=28),
        updated_at=ago(hours=8),
    )
    sofia_sa = add_application(
        candidate_id=sofia,
        job_id=sa,
        stage="Final Round",
        source="Website Careers Form",
        expected_salary=160000,
        agreed_start_date=None,
        offer_status="Not Started",
        disposition_reason="",
        applied_at=ago(days=23),
        updated_at=ago(days=2),
    )
    james_pm = add_application(
        candidate_id=james,
        job_id=pm,
        stage="Recruiter Screen",
        source="Referral",
        expected_salary=102000,
        agreed_start_date=None,
        offer_status="Not Started",
        disposition_reason="",
        applied_at=ago(days=10),
        updated_at=ago(days=5),
    )
    hannah_ea = add_application(
        candidate_id=hannah,
        job_id=ea,
        stage="Inbound",
        source="Shared Inbox (recruiting@)",
        expected_salary=68000,
        agreed_start_date=None,
        offer_status="Not Started",
        disposition_reason="",
        applied_at=ago(days=3),
        updated_at=ago(days=3),
    )
    noah_wae = add_application(
        candidate_id=noah,
        job_id=wae,
        stage="HM Interview",
        source="LinkedIn Outreach",
        expected_salary=118000,
        agreed_start_date=None,
        offer_status="Not Started",
        disposition_reason="",
        applied_at=ago(days=15),
        updated_at=ago(days=4),
    )

    add_score(
        application_id=maya_sa,
        candidate_id=maya,
        evaluator_name="David Hogg",
        evaluator_type="Human",
        interview_stage="HM Interview",
        keyword_fit_score=3,
        role_competency_score=3,
        communication_score=5,
        culture_add_score=4,
        recommendation="Hold / Future Role",
        strengths="Outstanding client presence. Stakeholders would trust her quickly, and her Monday.com hygiene is already at our bar.",
        concerns="Architecture depth is not where this Solutions Architect seat needs to be. Better matched to a delivery PM role.",
        created_at=ago(days=22),
    )
    add_score(
        application_id=maya_pm,
        candidate_id=maya,
        evaluator_name="Alana Payne",
        evaluator_type="Human",
        interview_stage="HM Interview",
        keyword_fit_score=5,
        role_competency_score=4,
        communication_score=5,
        culture_add_score=5,
        recommendation="Strong Yes",
        strengths="Already thinking in status reporting, timelines, and stakeholder maps. The silver-medalist note from Solutions Architect holds up.",
        concerns="Give her a crisp 30-60-90 so client comfort does not outrun the project plan.",
        created_at=ago(days=3),
    )
    add_score(
        application_id=jordan_wae,
        candidate_id=jordan,
        evaluator_name="David Hogg",
        evaluator_type="Human",
        interview_stage="Final Round",
        keyword_fit_score=5,
        role_competency_score=5,
        communication_score=4,
        culture_add_score=4,
        recommendation="Yes",
        strengths="Production n8n and Python. Clear runbooks. Can talk through webhook retries without hand-waving.",
        concerns="Wants to stay close to the tools. Confirm appetite for the client-facing parts of the build.",
        created_at=ago(days=2),
    )
    add_score(
        application_id=jordan_sa,
        candidate_id=jordan,
        evaluator_name="Courtney Fabiano",
        evaluator_type="Human",
        interview_stage="Recruiter Screen",
        keyword_fit_score=3,
        role_competency_score=3,
        communication_score=4,
        culture_add_score=4,
        recommendation="Hold / Future Role",
        strengths="Sharp communicator and already in our automation loop, so the re-match was cheap to run.",
        concerns="Enterprise architecture leadership and Salesforce program depth are thinner than Sofia's profile.",
        created_at=ago(days=6),
    )
    add_score(
        application_id=priya_ea,
        candidate_id=priya,
        evaluator_name="Courtney Fabiano",
        evaluator_type="Human",
        interview_stage="Recruiter Screen",
        keyword_fit_score=4,
        role_competency_score=4,
        communication_score=5,
        culture_add_score=5,
        recommendation="Yes",
        strengths="Referral from a current client operator. Calendar and travel examples were specific, not generic.",
        concerns="None material. Confirm hybrid days in Charleston before the offer.",
        created_at=ago(days=44),
    )
    add_score(
        application_id=priya_ea,
        candidate_id=priya,
        evaluator_name="Ashlee Jack",
        evaluator_type="Human",
        interview_stage="Final Round",
        keyword_fit_score=5,
        role_competency_score=5,
        communication_score=5,
        culture_add_score=4,
        recommendation="Strong Yes",
        strengths="Protected a partner's focus time in her last role and handled confidential board packets cleanly.",
        concerns="Will need a written map of which mailboxes she owns on day one.",
        created_at=ago(days=21),
    )
    add_score(
        application_id=marcus_wae,
        candidate_id=marcus,
        evaluator_name="David Hogg",
        evaluator_type="Human",
        interview_stage="HM Interview",
        keyword_fit_score=4,
        role_competency_score=5,
        communication_score=4,
        culture_add_score=4,
        recommendation="Yes",
        strengths="Has shipped Zapier and n8n in production and can document a handoff a client admin could run.",
        concerns="Salary expectation is at the top of the band. Worth it if the start date holds.",
        created_at=ago(days=9),
    )
    add_score(
        application_id=marcus_wae,
        candidate_id=marcus,
        evaluator_name="David Hogg",
        evaluator_type="Human",
        interview_stage="Final Round",
        keyword_fit_score=5,
        role_competency_score=5,
        communication_score=4,
        culture_add_score=4,
        recommendation="Strong Yes",
        strengths="Best build sample in the automation loop. Offer is out via Box Sign.",
        concerns="Competing process. Do not let the Box Sign packet sit unsigned through the week.",
        created_at=ago(days=3),
    )
    add_score(
        application_id=sofia_sa,
        candidate_id=sofia,
        evaluator_name="Courtney Fabiano",
        evaluator_type="Human",
        interview_stage="Recruiter Screen",
        keyword_fit_score=5,
        role_competency_score=4,
        communication_score=4,
        culture_add_score=4,
        recommendation="Yes",
        strengths="Careers-form resume matched the keyword set immediately: Salesforce, API integration, discovery.",
        concerns="Compensation is at the top of band. Worth a final-round conversation with David.",
        created_at=ago(days=18),
    )
    add_score(
        application_id=sofia_sa,
        candidate_id=sofia,
        evaluator_name="David Hogg",
        evaluator_type="Human",
        interview_stage="Final Round",
        keyword_fit_score=5,
        role_competency_score=5,
        communication_score=4,
        culture_add_score=4,
        recommendation="Strong Yes",
        strengths="Walked a Salesforce-to-ERP bridge without skipping auth, error handling, or the client workshop.",
        concerns="Start date flexibility is the open item, not capability.",
        created_at=ago(days=2),
    )
    add_score(
        application_id=james_pm,
        candidate_id=james,
        evaluator_name="Alana Payne",
        evaluator_type="Human",
        interview_stage="Recruiter Screen",
        keyword_fit_score=4,
        role_competency_score=4,
        communication_score=5,
        culture_add_score=4,
        recommendation="Yes",
        strengths="Referral with real status-reporting artifacts. Talks about timeline recovery instead of tools.",
        concerns="Pair him with Maya's loop carefully so we are not running two identical finalists blind.",
        created_at=ago(days=5),
    )
    add_score(
        application_id=noah_wae,
        candidate_id=noah,
        evaluator_name="David Hogg",
        evaluator_type="Human",
        interview_stage="HM Interview",
        keyword_fit_score=5,
        role_competency_score=4,
        communication_score=4,
        culture_add_score=3,
        recommendation="Yes",
        strengths="Python and n8n samples were concrete. Webhook auth explanation was the best of the HM round.",
        concerns="Client-facing discovery is lighter than the build skill. Keep Marcus ahead of him for the offer.",
        created_at=ago(days=4),
    )

    add_note(
        candidate_id=maya,
        application_id=maya_sa,
        author_name="David Hogg",
        note_type="Interview Feedback",
        body="HM interview for Solutions Architect. Maya is a calm communicator and would represent us well, but she is not the architect. I told Courtney she is a better fit for Client Delivery PM if that seat opens.",
        created_at=ago(days=22, hours=-2),
    )
    add_note(
        candidate_id=maya,
        application_id=maya_sa,
        author_name="Courtney Fabiano",
        note_type="Recruiting Note",
        body="Closed the Solutions Architect application as a silver medalist. Disposition: Great communicator, better suited for Client Delivery PM. Pool status set to reach out later. Do not lose her.",
        created_at=ago(days=18),
    )
    add_note(
        candidate_id=maya,
        application_id=maya_pm,
        author_name="Alana Payne",
        note_type="Interview Feedback",
        body="HM interview for Client Delivery PM. She already speaks in status reports and stakeholder maps. Strong yes from me. Scheduling Ashlee Jack only if we want an exec sanity check before offer.",
        created_at=ago(days=2),
    )
    add_note(
        candidate_id=jordan,
        application_id=jordan_wae,
        author_name="David Hogg",
        note_type="Interview Feedback",
        body="Final round on Workflow Automation Engineer went well. Jordan live-traced an n8n error path and a Python retry. I also asked Courtney to re-match him to Solutions Architect so we compare him with Sofia before anyone gets an offer.",
        created_at=ago(days=2, hours=-3),
    )
    add_note(
        candidate_id=jordan,
        application_id=jordan_sa,
        author_name="Courtney Fabiano",
        note_type="Phone Screen",
        body="Internal re-match screen for Solutions Architect. Jordan is interested, but his center of gravity is automation. Holding this application rather than advancing it past recruiter screen.",
        created_at=ago(days=6),
    )
    add_note(
        candidate_id=priya,
        application_id=priya_ea,
        author_name="Ashlee Jack",
        note_type="Interview Feedback",
        body="Final conversation. Priya is the EA hire. Offer signed in Box. Start date is already on the calendar and onboarding is in motion.",
        created_at=ago(days=20),
    )
    add_note(
        candidate_id=priya,
        application_id=priya_ea,
        author_name="Alana Payne",
        note_type="Recruiting Note",
        body="Benefits and payroll packet is referenced from the locked HR Box folder only. The ATS task is a pointer. No PHI was copied into this note.",
        created_at=ago(days=11),
    )
    add_note(
        candidate_id=marcus,
        application_id=marcus_wae,
        author_name="Courtney Fabiano",
        note_type="Recruiting Note",
        body="Offer packet generated from the Box template and sent via Box Sign. Expected salary $130,000. Agreed start date is three weeks out. Laptop and mailbox tasks are queued but not started.",
        created_at=ago(hours=8),
    )
    add_note(
        candidate_id=sofia,
        application_id=sofia_sa,
        author_name="David Hogg",
        note_type="Interview Feedback",
        body="Final round. Sofia is the Solutions Architect frontrunner. Her Salesforce-to-ERP story matched the keyword set and the actual work.",
        created_at=ago(days=2),
    )
    add_note(
        candidate_id=james,
        application_id=james_pm,
        author_name="Alana Payne",
        note_type="Phone Screen",
        body="Referral from a current delivery lead. James walked through a timeline recovery on a Monday.com board. Advance to HM if Maya's loop does not close this week.",
        created_at=ago(days=5),
    )
    add_note(
        candidate_id=hannah,
        application_id=hannah_ea,
        author_name="Courtney Fabiano",
        note_type="Email Placeholder",
        body="Forwarded from the shared mailbox recruiting@arvayaconsulting.com. Hannah asked about hybrid days in Charleston. Resume text is searchable. Phase 2 will ingest this mailbox directly.",
        created_at=ago(days=3),
    )
    add_note(
        candidate_id=noah,
        application_id=noah_wae,
        author_name="David Hogg",
        note_type="Interview Feedback",
        body="HM interview. Strong Python and webhook fundamentals. Keep him warm behind Marcus. Not a no — just not the first offer.",
        created_at=ago(days=4),
    )

    priya_start = (now - timedelta(days=12)).date()
    priya_tasks = [
        ("Box Offer Sign", "Completed", priya_start - timedelta(days=18)),
        ("NDA in Box", "Completed", priya_start - timedelta(days=16)),
        ("QuickBooks/Benefits HIPAA pointer", "Completed", priya_start - timedelta(days=10)),
        ("Email & Monday/ERP Provisioning", "In Progress", priya_start - timedelta(days=2)),
        ("Laptop Setup", "Completed", priya_start - timedelta(days=7)),
        ("Day-1 Orientation", "Completed", priya_start),
    ]
    for template, (title, status, due) in zip(ONBOARDING_TEMPLATE, priya_tasks, strict=True):
        add_task(
            application_id=priya_ea,
            candidate_id=priya,
            category=template["category"],
            task_title=title,
            assignee=template["assignee"],
            due_date=due,
            status=status,
            compliance_note=template["compliance_note"],
        )

    marcus_start = (now + timedelta(days=18)).date()
    marcus_status = {
        "Box Offer Sign": "In Progress",
        "NDA in Box": "Pending",
        "QuickBooks/Benefits HIPAA pointer": "Pending",
        "Email & Monday/ERP Provisioning": "Pending",
        "Laptop Setup": "Pending",
        "Day-1 Orientation": "Pending",
    }
    for template in ONBOARDING_TEMPLATE:
        add_task(
            application_id=marcus_wae,
            candidate_id=marcus,
            category=template["category"],
            task_title=template["task_title"],
            assignee=template["assignee"],
            due_date=marcus_start - timedelta(days=max(14 - template["due_in_days"], 0)),
            status=marcus_status[template["task_title"]],
            compliance_note=template["compliance_note"],
        )

    add_log(candidate_id=maya, application_id=maya_sa, actor="Courtney Fabiano", action_type="Applied to Job", field_name="job", old_value="", new_value="Solutions Architect", summary="Applied to Solutions Architect", when=ago(days=40))
    add_log(candidate_id=maya, application_id=maya_sa, actor="Courtney Fabiano", action_type="Stage Changed", field_name="stage", old_value="Inbound", new_value="Recruiter Screen", summary="Stage changed from Inbound to Recruiter Screen", when=ago(days=36))
    add_log(candidate_id=maya, application_id=maya_sa, actor="Courtney Fabiano", action_type="Stage Changed", field_name="stage", old_value="Recruiter Screen", new_value="HM Interview", summary="Stage changed from Recruiter Screen to HM Interview", when=ago(days=30))
    add_log(candidate_id=maya, application_id=maya_sa, actor="David Hogg", action_type="Scorecard Submitted", field_name="recommendation", old_value="", new_value="Hold / Future Role", summary="Scorecard submitted by David Hogg: Hold / Future Role (3.75)", when=ago(days=22))
    add_log(candidate_id=maya, application_id=maya_sa, actor="David Hogg", action_type="Note Added", field_name="note_type", old_value="", new_value="Interview Feedback", summary="Added interview feedback after the Solutions Architect HM round", when=ago(days=22, hours=-2))
    add_log(candidate_id=maya, application_id=maya_sa, actor="Courtney Fabiano", action_type="Stage Changed", field_name="stage", old_value="HM Interview", new_value="Rejected", summary="Stage changed from HM Interview to Rejected", when=ago(days=18, hours=1))
    add_log(candidate_id=maya, application_id=maya_sa, actor="Courtney Fabiano", action_type="Profile Updated", field_name="disposition_reason", old_value="", new_value=maya_reason, summary=f"Disposition reason changed from (empty) to {maya_reason}", when=ago(days=18))
    add_log(candidate_id=maya, application_id=None, actor="Courtney Fabiano", action_type="Profile Updated", field_name="pool_status", old_value="Active", new_value="Silver Medalist - Reach Out Later", summary="Pool status changed from Active to Silver Medalist - Reach Out Later", when=ago(days=18, hours=-1))
    add_log(candidate_id=maya, application_id=maya_pm, actor="Courtney Fabiano", action_type="Applied to Job", field_name="job", old_value="", new_value="Client Delivery PM", summary="Re-matched / Applied to Client Delivery PM", when=ago(days=12))
    add_log(candidate_id=maya, application_id=maya_pm, actor="Alana Payne", action_type="Stage Changed", field_name="stage", old_value="Inbound", new_value="Recruiter Screen", summary="Stage changed from Inbound to Recruiter Screen", when=ago(days=10))
    add_log(candidate_id=maya, application_id=maya_pm, actor="Alana Payne", action_type="Stage Changed", field_name="stage", old_value="Recruiter Screen", new_value="HM Interview", summary="Stage changed from Recruiter Screen to HM Interview", when=ago(days=4))
    add_log(candidate_id=maya, application_id=maya_pm, actor="Alana Payne", action_type="Scorecard Submitted", field_name="recommendation", old_value="", new_value="Strong Yes", summary="Scorecard submitted by Alana Payne: Strong Yes (4.75)", when=ago(days=3))
    add_log(candidate_id=maya, application_id=maya_pm, actor="Alana Payne", action_type="Note Added", field_name="note_type", old_value="", new_value="Interview Feedback", summary="Added HM interview feedback for Client Delivery PM", when=ago(days=2))

    add_log(candidate_id=jordan, application_id=jordan_wae, actor="Courtney Fabiano", action_type="Applied to Job", field_name="job", old_value="", new_value="Workflow Automation Engineer", summary="Applied to Workflow Automation Engineer", when=ago(days=26))
    add_log(candidate_id=jordan, application_id=jordan_wae, actor="Courtney Fabiano", action_type="Stage Changed", field_name="stage", old_value="Inbound", new_value="Recruiter Screen", summary="Stage changed from Inbound to Recruiter Screen", when=ago(days=22))
    add_log(candidate_id=jordan, application_id=jordan_wae, actor="David Hogg", action_type="Stage Changed", field_name="stage", old_value="HM Interview", new_value="Final Round", summary="Stage changed from HM Interview to Final Round", when=ago(days=3))
    add_log(candidate_id=jordan, application_id=jordan_wae, actor="David Hogg", action_type="Scorecard Submitted", field_name="recommendation", old_value="", new_value="Yes", summary="Scorecard submitted by David Hogg: Yes (4.50)", when=ago(days=2))
    add_log(candidate_id=jordan, application_id=jordan_sa, actor="Courtney Fabiano", action_type="Applied to Job", field_name="job", old_value="", new_value="Solutions Architect", summary="Re-matched / Applied to Solutions Architect", when=ago(days=8))
    add_log(candidate_id=jordan, application_id=jordan_sa, actor="Courtney Fabiano", action_type="Stage Changed", field_name="stage", old_value="Inbound", new_value="Recruiter Screen", summary="Stage changed from Inbound to Recruiter Screen", when=ago(days=6, hours=-2))
    add_log(candidate_id=jordan, application_id=jordan_sa, actor="Courtney Fabiano", action_type="Scorecard Submitted", field_name="recommendation", old_value="", new_value="Hold / Future Role", summary="Scorecard submitted by Courtney Fabiano: Hold / Future Role (3.50)", when=ago(days=6))

    add_log(candidate_id=priya, application_id=priya_ea, actor="Ashlee Jack", action_type="Applied to Job", field_name="job", old_value="", new_value="Executive Assistant", summary="Applied to Executive Assistant via referral", when=ago(days=52))
    add_log(candidate_id=priya, application_id=priya_ea, actor="Ashlee Jack", action_type="Scorecard Submitted", field_name="recommendation", old_value="", new_value="Strong Yes", summary="Scorecard submitted by Ashlee Jack: Strong Yes (4.75)", when=ago(days=21))
    add_log(candidate_id=priya, application_id=priya_ea, actor="Courtney Fabiano", action_type="Stage Changed", field_name="stage", old_value="Final Round", new_value="Offer", summary="Stage changed from Final Round to Offer", when=ago(days=19))
    add_log(candidate_id=priya, application_id=priya_ea, actor="Courtney Fabiano", action_type="Offer Placeholder Triggered", field_name="offer_status", old_value="Draft in Box", new_value="Sent via Box Sign", summary="Offer status changed from Draft in Box to Sent via Box Sign", when=ago(days=18))
    add_log(candidate_id=priya, application_id=priya_ea, actor="Courtney Fabiano", action_type="Offer Placeholder Triggered", field_name="offer_status", old_value="Sent via Box Sign", new_value="Signed", summary="Offer status changed from Sent via Box Sign to Signed", when=ago(days=16))
    add_log(candidate_id=priya, application_id=priya_ea, actor="Courtney Fabiano", action_type="Stage Changed", field_name="stage", old_value="Offer", new_value="Hired", summary="Stage changed from Offer to Hired", when=ago(days=15))
    add_log(candidate_id=priya, application_id=None, actor="Courtney Fabiano", action_type="Profile Updated", field_name="pool_status", old_value="Active", new_value="Hired Employee", summary="Pool status changed from Active to Hired Employee", when=ago(days=15, hours=-1))
    add_log(candidate_id=priya, application_id=priya_ea, actor="Alana Payne", action_type="Onboarding Updated", field_name="task", old_value="Pending", new_value="Completed", summary="QuickBooks/Benefits HIPAA pointer marked Completed. Packet remains in the locked HR Box folder.", when=ago(days=11))
    add_log(candidate_id=priya, application_id=priya_ea, actor="David Hogg", action_type="Onboarding Updated", field_name="status", old_value="Pending", new_value="In Progress", summary="Email & Monday/ERP Provisioning moved to In Progress", when=ago(days=1))

    add_log(candidate_id=marcus, application_id=marcus_wae, actor="Courtney Fabiano", action_type="Applied to Job", field_name="job", old_value="", new_value="Workflow Automation Engineer", summary="Applied to Workflow Automation Engineer", when=ago(days=28))
    add_log(candidate_id=marcus, application_id=marcus_wae, actor="David Hogg", action_type="Scorecard Submitted", field_name="recommendation", old_value="", new_value="Strong Yes", summary="Scorecard submitted by David Hogg: Strong Yes (4.50)", when=ago(days=3))
    add_log(candidate_id=marcus, application_id=marcus_wae, actor="Courtney Fabiano", action_type="Stage Changed", field_name="stage", old_value="Final Round", new_value="Offer", summary="Stage changed from Final Round to Offer", when=ago(days=1))
    add_log(candidate_id=marcus, application_id=marcus_wae, actor="Courtney Fabiano", action_type="Onboarding Updated", field_name="checklist", old_value="", new_value="6 tasks", summary="Onboarding checklist created (6 tasks) for Workflow Automation Engineer", when=ago(days=1, hours=-1))
    add_log(candidate_id=marcus, application_id=marcus_wae, actor="Courtney Fabiano", action_type="Offer Placeholder Triggered", field_name="offer_status", old_value="Draft in Box", new_value="Sent via Box Sign", summary="Offer status changed from Draft in Box to Sent via Box Sign", when=ago(hours=8))
    add_log(candidate_id=marcus, application_id=None, actor="Courtney Fabiano", action_type="Resume Uploaded", field_name="box_sync_status", old_value="Placeholder Linked", new_value="Mirrored to Box Folder", summary="Resume mirrored to locked Box folder BOX-CAND-1004", when=ago(hours=7))

    add_log(candidate_id=sofia, application_id=sofia_sa, actor="Courtney Fabiano", action_type="Applied to Job", field_name="job", old_value="", new_value="Solutions Architect", summary="Applied to Solutions Architect from the careers form", when=ago(days=23))
    add_log(candidate_id=sofia, application_id=sofia_sa, actor="David Hogg", action_type="Stage Changed", field_name="stage", old_value="HM Interview", new_value="Final Round", summary="Stage changed from HM Interview to Final Round", when=ago(days=4))
    add_log(candidate_id=sofia, application_id=sofia_sa, actor="David Hogg", action_type="Scorecard Submitted", field_name="recommendation", old_value="", new_value="Strong Yes", summary="Scorecard submitted by David Hogg: Strong Yes (4.50)", when=ago(days=2))

    add_log(candidate_id=james, application_id=james_pm, actor="Alana Payne", action_type="Applied to Job", field_name="job", old_value="", new_value="Client Delivery PM", summary="Applied to Client Delivery PM via referral", when=ago(days=10))
    add_log(candidate_id=james, application_id=james_pm, actor="Alana Payne", action_type="Stage Changed", field_name="stage", old_value="Inbound", new_value="Recruiter Screen", summary="Stage changed from Inbound to Recruiter Screen", when=ago(days=6))
    add_log(candidate_id=james, application_id=james_pm, actor="Alana Payne", action_type="Scorecard Submitted", field_name="recommendation", old_value="", new_value="Yes", summary="Scorecard submitted by Alana Payne: Yes (4.25)", when=ago(days=5))

    add_log(candidate_id=hannah, application_id=hannah_ea, actor="Courtney Fabiano", action_type="Applied to Job", field_name="source", old_value="", new_value="Shared Inbox (recruiting@)", summary="Applied to Executive Assistant from the shared inbox", when=ago(days=3))
    add_log(candidate_id=hannah, application_id=hannah_ea, actor="Courtney Fabiano", action_type="Note Added", field_name="note_type", old_value="", new_value="Email Placeholder", summary="Logged the shared-inbox email as a placeholder until Phase 2 mailbox ingest", when=ago(days=3, hours=-1))

    add_log(candidate_id=noah, application_id=noah_wae, actor="David Hogg", action_type="Applied to Job", field_name="job", old_value="", new_value="Workflow Automation Engineer", summary="Applied to Workflow Automation Engineer via LinkedIn outreach", when=ago(days=15))
    add_log(candidate_id=noah, application_id=noah_wae, actor="David Hogg", action_type="Stage Changed", field_name="stage", old_value="Recruiter Screen", new_value="HM Interview", summary="Stage changed from Recruiter Screen to HM Interview", when=ago(days=5))
    add_log(candidate_id=noah, application_id=noah_wae, actor="David Hogg", action_type="Scorecard Submitted", field_name="recommendation", old_value="", new_value="Yes", summary="Scorecard submitted by David Hogg: Yes (4.00)", when=ago(days=4))


def ensure_seed_resume_files() -> None:
    RESUME_DIR.mkdir(parents=True, exist_ok=True)
    resumes = {
        "seed_maya_chen.txt": "Maya Chen — Senior Solutions Consultant, Coastal Digital\n\nClient-facing consultant. Discovery workshops, status reporting, Monday.com, stakeholder communication, light Salesforce administration, timeline ownership.\n",
        "seed_jordan_hale.txt": "Jordan Hale — Workflow Engineer, Harborline Systems\n\nn8n, Python, webhooks, API retries, Monday.com, Zapier, process automation. Pairs with architects; not an enterprise Salesforce lead.\n",
        "seed_priya_nair.txt": "Priya Nair — Executive Assistant, Palmetto Advisory\n\nCalendar management, travel coordination, confidential board materials, Microsoft 365, Slack, executive support.\n",
        "seed_marcus_webb.txt": "Marcus Webb — Automation Engineer, Blue Heron Labs\n\nProduction Zapier, n8n, and Python. API integrations for onboarding and billing. Runbooks for client admins.\n",
        "seed_sofia_alvarez.txt": "Sofia Alvarez — Solutions Architect, Meridian Works\n\nDiscovery, stakeholder workshops, API integration, system design, Salesforce-to-ERP bridge.\n",
        "seed_james_okonkwo.txt": "James Okonkwo — Client Delivery Lead, Oak & Pine Co.\n\nProject management, client communication, status reporting, Monday.com, timeline recovery.\n",
        "seed_hannah_brooks.txt": "Hannah Brooks — Operations Coordinator, Lowcountry Health Partners\n\nMicrosoft 365, calendar management, travel coordination, developing executive support.\n",
        "seed_noah_kim.txt": "Noah Kim — Integration Developer, Signal North\n\nPython, n8n, webhooks, API authentication, process automation.\n",
    }
    for filename, body in resumes.items():
        path = RESUME_DIR / filename
        if not path.exists():
            path.write_text(body, encoding="utf-8")


def init_db() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    wait_for_db()
    with engine.begin() as conn:
        conn.execute(text("SELECT pg_advisory_xact_lock(48291001)"))
        for statement in schema_statements():
            conn.execute(text(statement))
        existing = int(conn.execute(text("SELECT COUNT(*) FROM jobs")).scalar_one())
        if existing == 0:
            seed(conn)
            logger.info("Seeded Arvaya recruiting demo data")
        else:
            logger.info("Existing recruiting data retained (%s jobs)", existing)
        rename_internal_names(conn)
        backfill_posting_bodies(conn)
    ensure_seed_resume_files()
