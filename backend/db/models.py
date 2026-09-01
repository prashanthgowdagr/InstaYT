"""SQLAlchemy ORM models for InstaYT.

All five tables in the data model are defined here, matching the schemas
in .aah/architecture/data-model.md §2 Per-Module Extensions.
"""

from __future__ import annotations

import datetime

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    """Declarative base shared across all models."""


class IngestJob(Base):
    """Tracks a single video ingest session (MOD-001 owner)."""

    __tablename__ = "ingest_jobs"

    id = Column(String, primary_key=True)  # UUID
    source_type = Column(String, nullable=False)  # "url" | "file"
    source_url = Column(String, nullable=True)
    file_path = Column(String, nullable=False)
    duration_s = Column(Integer, nullable=True)
    status = Column(
        String, nullable=False, default="pending"
    )  # pending|downloading|validating|ready|error
    error_message = Column(String, nullable=True)
    created_at = Column(
        DateTime, nullable=False, default=datetime.datetime.utcnow
    )

    process_jobs = relationship("ProcessJob", back_populates="ingest_job")


class ProcessJob(Base):
    """Video processing job — trim + FFmpeg (MOD-002 owner)."""

    __tablename__ = "process_jobs"

    id = Column(String, primary_key=True)  # UUID
    ingest_id = Column(String, ForeignKey("ingest_jobs.id"), nullable=False)
    trim_start = Column(Integer, nullable=False, default=0)
    trim_end = Column(Integer, nullable=True)
    output_path = Column(String, nullable=True)
    thumbnail_path = Column(String, nullable=True)
    status = Column(String, nullable=False, default="pending")  # pending|converting|done|error
    error_message = Column(String, nullable=True)
    created_at = Column(
        DateTime, nullable=False, default=datetime.datetime.utcnow
    )

    ingest_job = relationship("IngestJob", back_populates="process_jobs")
    metadata_drafts = relationship("MetadataDraft", back_populates="process_job")


class MetadataDraft(Base):
    """AI-generated or user-edited metadata draft (MOD-003 owner)."""

    __tablename__ = "metadata_drafts"

    id = Column(String, primary_key=True)  # UUID
    process_id = Column(String, ForeignKey("process_jobs.id"), nullable=False)
    status = Column(String, nullable=False, default="generating")  # generating|ready
    niche = Column(String, nullable=True)
    title = Column(String, nullable=True)
    description = Column(String, nullable=True)
    hashtags = Column(String, nullable=True)  # comma-separated
    keywords = Column(String, nullable=True)  # comma-separated
    category = Column(String, nullable=True)
    ai_generated = Column(Boolean, nullable=False, default=False)
    created_at = Column(
        DateTime, nullable=False, default=datetime.datetime.utcnow
    )

    process_job = relationship("ProcessJob", back_populates="metadata_drafts")
    uploads = relationship("Upload", back_populates="metadata_draft")


class Upload(Base):
    """YouTube upload record (MOD-004 owner)."""

    __tablename__ = "uploads"

    id = Column(String, primary_key=True)  # UUID
    metadata_id = Column(String, ForeignKey("metadata_drafts.id"), nullable=False)
    youtube_video_id = Column(String, nullable=True)
    youtube_url = Column(String, nullable=True)
    status = Column(String, nullable=False, default="pending")  # pending|uploading|success|failed
    progress_pct = Column(Integer, nullable=True, default=0)
    error_message = Column(String, nullable=True)
    created_at = Column(
        DateTime, nullable=False, default=datetime.datetime.utcnow
    )
    updated_at = Column(
        DateTime, nullable=False, default=datetime.datetime.utcnow
    )

    metadata_draft = relationship("MetadataDraft", back_populates="uploads")


class AppSettings(Base):
    """Key-value store for application settings (MOD-006 owner)."""

    __tablename__ = "app_settings"

    key = Column(String, primary_key=True)
    value_encrypted = Column(String, nullable=False)
    created_at = Column(
        DateTime, nullable=False, default=datetime.datetime.utcnow
    )
    updated_at = Column(
        DateTime, nullable=False, default=datetime.datetime.utcnow
    )
