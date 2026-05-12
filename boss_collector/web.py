from __future__ import annotations

import csv
import io
from typing import Annotated

import uvicorn
from fastapi import BackgroundTasks, Depends, FastAPI, Form, Request
from fastapi.responses import RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from .collect import collect_task
from .config import BASE_DIR, settings
from .database import get_session, init_schema
from .models import Application, CollectionRun, SearchTask
from .stats import dashboard_summary, recent_runs, search_jobs, weekly_refresh_rows
from .timeutils import now_local


app = FastAPI(title="BOSS 岗位数据助手")
templates = Jinja2Templates(directory=str(BASE_DIR / "boss_collector" / "templates"))
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "boss_collector" / "static")), name="static")


@app.on_event("startup")
def startup() -> None:
    try:
        init_schema()
        app.state.db_error = ""
    except Exception as exc:
        app.state.db_error = str(exc)


def db_session():
    yield from get_session()


def database_error(request: Request) -> str:
    return getattr(request.app.state, "db_error", "")


def db_error_response(request: Request, error: str):
    return templates.TemplateResponse(
        request,
        "db_error.html",
        {
            "error": error,
        },
        status_code=503,
    )


@app.get("/")
def index(request: Request, session: Annotated[Session, Depends(db_session)]):
    if error := database_error(request):
        return db_error_response(request, error)
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "summary": dashboard_summary(session),
            "runs": recent_runs(session),
            "refresh_rows": weekly_refresh_rows(session),
        },
    )


@app.get("/tasks")
def tasks(request: Request, session: Annotated[Session, Depends(db_session)]):
    if error := database_error(request):
        return db_error_response(request, error)
    task_rows = list(
        session.scalars(select(SearchTask).order_by(desc(SearchTask.created_at))).all()
    )
    return templates.TemplateResponse(
        request,
        "tasks.html",
        {
            "tasks": task_rows,
            "default_max_pages": settings.default_max_pages,
        },
    )


@app.post("/tasks")
def create_task(
    request: Request,
    session: Annotated[Session, Depends(db_session)],
    name: Annotated[str, Form()],
    search_url: Annotated[str, Form()],
    keyword: Annotated[str, Form()] = "",
    city: Annotated[str, Form()] = "",
    salary_range: Annotated[str, Form()] = "",
    experience: Annotated[str, Form()] = "",
    education: Annotated[str, Form()] = "",
    max_pages: Annotated[int, Form()] = 5,
    notes: Annotated[str, Form()] = "",
    enabled: Annotated[str | None, Form()] = None,
):
    if error := database_error(request):
        return db_error_response(request, error)
    task = SearchTask(
        name=name.strip(),
        keyword=keyword.strip(),
        city=city.strip(),
        salary_range=salary_range.strip(),
        experience=experience.strip(),
        education=education.strip(),
        search_url=search_url.strip(),
        max_pages=max(1, max_pages),
        notes=notes.strip(),
        enabled=enabled is not None,
    )
    session.add(task)
    session.commit()
    return RedirectResponse("/tasks", status_code=303)


@app.post("/tasks/{task_id}/toggle")
def toggle_task(task_id: int, session: Annotated[Session, Depends(db_session)]):
    task = session.get(SearchTask, task_id)
    if task is not None:
        task.enabled = not task.enabled
        task.updated_at = now_local()
        session.commit()
    return RedirectResponse("/tasks", status_code=303)


@app.post("/tasks/{task_id}/run")
def run_task(task_id: int, background_tasks: BackgroundTasks):
    background_tasks.add_task(collect_task, task_id, False)
    return RedirectResponse("/runs", status_code=303)


@app.get("/jobs")
def jobs(
    request: Request,
    session: Annotated[Session, Depends(db_session)],
    q: str = "",
    city: str = "",
    status: str = "",
):
    if error := database_error(request):
        return db_error_response(request, error)
    rows = search_jobs(session, q=q.strip(), city=city.strip(), status=status.strip())
    return templates.TemplateResponse(
        request,
        "jobs.html",
        {
            "rows": rows,
            "q": q,
            "city": city,
            "status": status,
            "statuses": ["未投递", "已投递", "沟通中", "约面", "不合适", "收藏"],
        },
    )


@app.post("/jobs/{job_id}/application")
def update_application(
    request: Request,
    job_id: int,
    session: Annotated[Session, Depends(db_session)],
    status: Annotated[str, Form()],
    notes: Annotated[str, Form()] = "",
):
    if error := database_error(request):
        return db_error_response(request, error)
    application = session.scalar(select(Application).where(Application.job_id == job_id))
    if application is None:
        application = Application(job_id=job_id)
        session.add(application)
    application.status = status
    application.notes = notes.strip()
    if status == "已投递" and application.applied_at is None:
        application.applied_at = now_local()
    application.updated_at = now_local()
    session.commit()
    return RedirectResponse("/jobs", status_code=303)


@app.get("/runs")
def runs(request: Request, session: Annotated[Session, Depends(db_session)]):
    if error := database_error(request):
        return db_error_response(request, error)
    rows = list(
        session.scalars(select(CollectionRun).order_by(desc(CollectionRun.started_at)).limit(100)).all()
    )
    return templates.TemplateResponse(request, "runs.html", {"runs": rows})


@app.get("/export/jobs.csv")
def export_jobs(session: Annotated[Session, Depends(db_session)]):
    output = io.StringIO()
    output.write("\ufeff")
    writer = csv.writer(output)
    writer.writerow(
        [
            "公司名称",
            "岗位名称",
            "薪资",
            "地点",
            "经验",
            "学历",
            "HR",
            "投递状态",
            "链接",
            "行业",
            "公司规模",
            "首次发现",
            "最近出现",
        ]
    )
    for job, company, application in search_jobs(session, limit=10000):
        writer.writerow(
            [
                company.name if company else "",
                job.title,
                job.latest_salary_text,
                job.location,
                job.latest_experience,
                job.latest_education,
                job.latest_hr,
                application.status if application else "未投递",
                job.job_url,
                company.industry if company else "",
                company.scale if company else "",
                job.first_seen_at,
                job.last_seen_at,
            ]
        )
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="boss_jobs.csv"'},
    )


@app.post("/db/retry")
def retry_database():
    try:
        init_schema()
        app.state.db_error = ""
        return RedirectResponse("/", status_code=303)
    except Exception as exc:
        app.state.db_error = str(exc)
        return RedirectResponse("/", status_code=303)


def main() -> None:
    uvicorn.run("boss_collector.web:app", host=settings.app_host, port=settings.app_port, reload=False)


if __name__ == "__main__":
    main()
