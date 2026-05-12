from __future__ import annotations

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base
from .timeutils import now_local


class SearchTask(Base):
    __tablename__ = "search_tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    keyword: Mapped[str] = mapped_column(String(120), default="")
    city: Mapped[str] = mapped_column(String(120), default="")
    salary_range: Mapped[str] = mapped_column(String(80), default="")
    experience: Mapped[str] = mapped_column(String(80), default="")
    education: Mapped[str] = mapped_column(String(80), default="")
    search_url: Mapped[str] = mapped_column(Text, nullable=False)
    max_pages: Mapped[int] = mapped_column(Integer, default=5)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[object] = mapped_column(DateTime, default=now_local)
    updated_at: Mapped[object] = mapped_column(DateTime, default=now_local, onupdate=now_local)

    runs: Mapped[list["CollectionRun"]] = relationship(back_populates="task")
    snapshots: Mapped[list["JobSnapshot"]] = relationship(back_populates="task")


class Company(Base):
    __tablename__ = "companies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    industry: Mapped[str] = mapped_column(String(255), default="")
    scale: Mapped[str] = mapped_column(String(120), default="")
    created_at: Mapped[object] = mapped_column(DateTime, default=now_local)
    updated_at: Mapped[object] = mapped_column(DateTime, default=now_local, onupdate=now_local)

    jobs: Mapped[list["Job"]] = relationship(back_populates="company")


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        UniqueConstraint("platform", "external_key", name="uq_jobs_platform_external_key"),
        Index("ix_jobs_title_city", "title", "city"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    platform: Mapped[str] = mapped_column(String(40), default="boss")
    external_key: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id"), nullable=True)
    city: Mapped[str] = mapped_column(String(120), default="")
    location: Mapped[str] = mapped_column(String(255), default="")
    job_url: Mapped[str] = mapped_column(Text, default="")
    first_seen_at: Mapped[object] = mapped_column(DateTime, default=now_local)
    last_seen_at: Mapped[object] = mapped_column(DateTime, default=now_local)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    latest_salary_text: Mapped[str] = mapped_column(String(120), default="")
    latest_salary_min_k: Mapped[float | None] = mapped_column(Float, nullable=True)
    latest_salary_max_k: Mapped[float | None] = mapped_column(Float, nullable=True)
    latest_salary_months: Mapped[int | None] = mapped_column(Integer, nullable=True)
    latest_experience: Mapped[str] = mapped_column(String(120), default="")
    latest_education: Mapped[str] = mapped_column(String(120), default="")
    latest_hr: Mapped[str] = mapped_column(String(120), default="")
    latest_publish_time_text: Mapped[str] = mapped_column(String(120), default="")
    latest_rank_no: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[object] = mapped_column(DateTime, default=now_local)
    updated_at: Mapped[object] = mapped_column(DateTime, default=now_local, onupdate=now_local)

    company: Mapped[Company | None] = relationship(back_populates="jobs")
    snapshots: Mapped[list["JobSnapshot"]] = relationship(back_populates="job")
    application: Mapped["Application | None"] = relationship(back_populates="job", uselist=False)


class CollectionRun(Base):
    __tablename__ = "collection_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_id: Mapped[int | None] = mapped_column(ForeignKey("search_tasks.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="running")
    started_at: Mapped[object] = mapped_column(DateTime, default=now_local)
    finished_at: Mapped[object | None] = mapped_column(DateTime, nullable=True)
    message: Mapped[str] = mapped_column(Text, default="")
    total_seen: Mapped[int] = mapped_column(Integer, default=0)
    new_jobs: Mapped[int] = mapped_column(Integer, default=0)
    updated_jobs: Mapped[int] = mapped_column(Integer, default=0)

    task: Mapped[SearchTask | None] = relationship(back_populates="runs")
    snapshots: Mapped[list["JobSnapshot"]] = relationship(back_populates="run")


class JobSnapshot(Base):
    __tablename__ = "job_snapshots"
    __table_args__ = (
        Index("ix_snapshots_collected_job", "collected_at", "job_id"),
        Index("ix_snapshots_task_collected", "task_id", "collected_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"), nullable=False)
    task_id: Mapped[int | None] = mapped_column(ForeignKey("search_tasks.id"), nullable=True)
    run_id: Mapped[int | None] = mapped_column(ForeignKey("collection_runs.id"), nullable=True)
    collected_at: Mapped[object] = mapped_column(DateTime, default=now_local)
    rank_no: Mapped[int | None] = mapped_column(Integer, nullable=True)

    title: Mapped[str] = mapped_column(String(255), default="")
    company_name: Mapped[str] = mapped_column(String(255), default="")
    salary_text: Mapped[str] = mapped_column(String(120), default="")
    salary_min_k: Mapped[float | None] = mapped_column(Float, nullable=True)
    salary_max_k: Mapped[float | None] = mapped_column(Float, nullable=True)
    salary_months: Mapped[int | None] = mapped_column(Integer, nullable=True)
    location: Mapped[str] = mapped_column(String(255), default="")
    experience: Mapped[str] = mapped_column(String(120), default="")
    education: Mapped[str] = mapped_column(String(120), default="")
    hr_name: Mapped[str] = mapped_column(String(120), default="")
    publish_time_text: Mapped[str] = mapped_column(String(120), default="")
    industry: Mapped[str] = mapped_column(String(255), default="")
    company_scale: Mapped[str] = mapped_column(String(120), default="")
    raw_json: Mapped[str] = mapped_column(Text, default="")

    job: Mapped[Job] = relationship(back_populates="snapshots")
    task: Mapped[SearchTask | None] = relationship(back_populates="snapshots")
    run: Mapped[CollectionRun | None] = relationship(back_populates="snapshots")


class Application(Base):
    __tablename__ = "applications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(String(40), default="未投递")
    applied_at: Mapped[object | None] = mapped_column(DateTime, nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[object] = mapped_column(DateTime, default=now_local)
    updated_at: Mapped[object] = mapped_column(DateTime, default=now_local, onupdate=now_local)

    job: Mapped[Job] = relationship(back_populates="application")
