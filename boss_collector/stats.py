from __future__ import annotations

from datetime import datetime, time, timedelta

from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session

from .models import CollectionRun, Company, Job, JobSnapshot
from .timeutils import now_local


def today_start() -> datetime:
    return datetime.combine(now_local().date(), time.min)


def week_start() -> datetime:
    today = now_local().date()
    monday = today - timedelta(days=today.weekday())
    return datetime.combine(monday, time.min)


def dashboard_summary(session: Session) -> dict:
    start_today = today_start()
    start_week = week_start()
    total_jobs = session.scalar(select(func.count(Job.id))) or 0
    new_today = session.scalar(select(func.count(Job.id)).where(Job.first_seen_at >= start_today)) or 0
    seen_today = (
        session.scalar(
            select(func.count(func.distinct(JobSnapshot.job_id))).where(
                JobSnapshot.collected_at >= start_today
            )
        )
        or 0
    )
    seen_week = (
        session.scalar(
            select(func.count(func.distinct(JobSnapshot.job_id))).where(
                JobSnapshot.collected_at >= start_week
            )
        )
        or 0
    )
    return {
        "total_jobs": total_jobs,
        "new_today": new_today,
        "seen_today": seen_today,
        "seen_week": seen_week,
    }


def recent_runs(session: Session, limit: int = 10) -> list[CollectionRun]:
    return list(
        session.scalars(
            select(CollectionRun).order_by(desc(CollectionRun.started_at)).limit(limit)
        ).all()
    )


def weekly_refresh_rows(session: Session, limit: int = 30) -> list[dict]:
    start = week_start()
    rows = (
        session.query(
            Job,
            Company,
            func.count(JobSnapshot.id).label("snapshot_count"),
            func.count(func.distinct(func.date(JobSnapshot.collected_at))).label("seen_days"),
            func.count(func.distinct(JobSnapshot.publish_time_text)).label("publish_versions"),
            func.min(JobSnapshot.collected_at).label("first_seen_this_week"),
            func.max(JobSnapshot.collected_at).label("last_seen_this_week"),
        )
        .join(JobSnapshot, JobSnapshot.job_id == Job.id)
        .outerjoin(Company, Company.id == Job.company_id)
        .filter(JobSnapshot.collected_at >= start)
        .group_by(Job.id, Company.id)
        .order_by(desc("snapshot_count"), desc("seen_days"), desc("last_seen_this_week"))
        .limit(limit)
        .all()
    )
    return [
        {
            "job": job,
            "company": company,
            "snapshot_count": snapshot_count,
            "seen_days": seen_days,
            "publish_versions": publish_versions,
            "first_seen_this_week": first_seen_this_week,
            "last_seen_this_week": last_seen_this_week,
        }
        for job, company, snapshot_count, seen_days, publish_versions, first_seen_this_week, last_seen_this_week in rows
    ]


def search_jobs(session: Session, q: str = "", city: str = "", status: str = "", limit: int = 300):
    from .models import Application

    stmt = (
        select(Job, Company, Application)
        .outerjoin(Company, Company.id == Job.company_id)
        .outerjoin(Application, Application.job_id == Job.id)
        .order_by(desc(Job.last_seen_at))
        .limit(limit)
    )
    if q:
        pattern = f"%{q}%"
        stmt = stmt.where(or_(Job.title.like(pattern), Company.name.like(pattern)))
    if city:
        stmt = stmt.where(Job.city.like(f"%{city}%"))
    if status:
        stmt = stmt.where(Application.status == status)
    return list(session.execute(stmt).all())
