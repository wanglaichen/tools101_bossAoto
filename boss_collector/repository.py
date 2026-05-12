from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit, urlunsplit

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Application, CollectionRun, Company, Job, JobSnapshot, SearchTask
from .parsing import clean_text, parse_salary_to_k
from .timeutils import now_local


BOSS_BASE_URL = "https://www.zhipin.com"


@dataclass
class UpsertResult:
    job: Job
    is_new: bool


def canonicalize_url(url: str) -> str:
    if not url:
        return ""
    absolute = urljoin(BOSS_BASE_URL, url)
    parts = urlsplit(absolute)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def fingerprint_job(company_name: str, title: str, location: str, job_url: str) -> str:
    canonical = canonicalize_url(job_url)
    if canonical and "/job_detail/" in canonical:
        raw = canonical
    else:
        raw = "|".join(
            [
                clean_text(company_name).lower(),
                clean_text(title).lower(),
                clean_text(location).lower(),
            ]
        )
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


def get_or_create_company(session: Session, name: str, industry: str = "", scale: str = "") -> Company:
    name = clean_text(name) or "未知公司"
    company = session.scalar(select(Company).where(Company.name == name))
    if company is None:
        company = Company(name=name, industry=clean_text(industry), scale=clean_text(scale))
        session.add(company)
        session.flush()
    else:
        changed = False
        if industry and company.industry != industry:
            company.industry = clean_text(industry)
            changed = True
        if scale and company.scale != scale:
            company.scale = clean_text(scale)
            changed = True
        if changed:
            company.updated_at = now_local()
    return company


def create_run(session: Session, task: SearchTask) -> CollectionRun:
    run = CollectionRun(task_id=task.id, status="running", started_at=now_local())
    session.add(run)
    session.commit()
    session.refresh(run)
    return run


def finish_run(
    session: Session,
    run: CollectionRun,
    status: str,
    message: str = "",
    total_seen: int | None = None,
    new_jobs: int | None = None,
    updated_jobs: int | None = None,
) -> None:
    run.status = status
    run.finished_at = now_local()
    run.message = message
    if total_seen is not None:
        run.total_seen = total_seen
    if new_jobs is not None:
        run.new_jobs = new_jobs
    if updated_jobs is not None:
        run.updated_jobs = updated_jobs
    session.commit()


def upsert_job_snapshot(
    session: Session,
    task: SearchTask,
    run: CollectionRun,
    item: dict,
    rank_no: int,
) -> UpsertResult:
    title = clean_text(item.get("title"))
    company_name = clean_text(item.get("company_name"))
    location = clean_text(item.get("location"))
    job_url = canonicalize_url(clean_text(item.get("job_url")))
    industry = clean_text(item.get("industry"))
    company_scale = clean_text(item.get("company_scale"))
    salary_text = clean_text(item.get("salary"))
    experience = clean_text(item.get("experience"))
    education = clean_text(item.get("education"))
    hr_name = clean_text(item.get("hr_name"))
    publish_time_text = clean_text(item.get("publish_time_text"))
    city = clean_text(task.city) or location.split("·")[0].split("-")[0]

    parsed_salary = parse_salary_to_k(salary_text)
    external_key = fingerprint_job(company_name, title, location, job_url)
    company = get_or_create_company(session, company_name, industry, company_scale)

    job = session.scalar(
        select(Job).where(Job.platform == "boss", Job.external_key == external_key)
    )
    is_new = job is None
    now = now_local()
    if job is None:
        job = Job(
            platform="boss",
            external_key=external_key,
            title=title,
            company_id=company.id,
            city=city,
            location=location,
            job_url=job_url,
            first_seen_at=now,
        )
        session.add(job)
        session.flush()
    else:
        job.title = title or job.title
        job.company_id = company.id
        job.city = city or job.city
        job.location = location or job.location
        job.job_url = job_url or job.job_url
        job.is_active = True

    job.last_seen_at = now
    job.latest_salary_text = salary_text
    job.latest_salary_min_k = parsed_salary.min_k
    job.latest_salary_max_k = parsed_salary.max_k
    job.latest_salary_months = parsed_salary.months
    job.latest_experience = experience
    job.latest_education = education
    job.latest_hr = hr_name
    job.latest_publish_time_text = publish_time_text
    job.latest_rank_no = rank_no
    job.updated_at = now

    snapshot = JobSnapshot(
        job_id=job.id,
        task_id=task.id,
        run_id=run.id,
        collected_at=now,
        rank_no=rank_no,
        title=title,
        company_name=company_name,
        salary_text=salary_text,
        salary_min_k=parsed_salary.min_k,
        salary_max_k=parsed_salary.max_k,
        salary_months=parsed_salary.months,
        location=location,
        experience=experience,
        education=education,
        hr_name=hr_name,
        publish_time_text=publish_time_text,
        industry=industry,
        company_scale=company_scale,
        raw_json=json.dumps(item, ensure_ascii=False),
    )
    session.add(snapshot)

    if is_new:
        session.add(Application(job_id=job.id, status="未投递"))

    return UpsertResult(job=job, is_new=is_new)
