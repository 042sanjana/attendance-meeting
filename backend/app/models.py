"""
SQLAlchemy ORM models.

- Employee: emp_id is the unique primary key. Duplicate employees (same
  emp_id) are never re-inserted; only their name is refreshed if changed.
- Attendance: one row per employee per date, enforced with a UNIQUE
  constraint on (emp_id, date). Re-uploading a file with the same
  emp_id + date UPDATES the existing row instead of creating a duplicate,
  so full attendance history is preserved and never duplicated.
- UploadLog: keeps an audit trail of every Excel upload (for the
  "preview of inserted/updated records" requirement and error history).
"""
from sqlalchemy import (
    Column,
    String,
    Integer,
    Date,
    Time,
    Text,
    ForeignKey,
    DateTime,
    UniqueConstraint,
    Index,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from .database import Base


class Employee(Base):
    __tablename__ = "employees"

    emp_id = Column(String(50), primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    email = Column(String(255), nullable=True)
    phone = Column(String(50), nullable=True)
    dob = Column(Date, nullable=True)
    gender = Column(String(30), nullable=True)
    department = Column(String(120), nullable=True)
    designation = Column(String(120), nullable=True)
    reporting_manager = Column(String(200), nullable=True)
    location = Column(String(200), nullable=True)
    joining_date = Column(Date, nullable=True)
    photo_url = Column(String(500), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    attendance_records = relationship(
        "Attendance",
        back_populates="employee",
        cascade="all, delete-orphan",
        order_by="Attendance.date.desc()",
    )


class Attendance(Base):
    __tablename__ = "attendance"

    id = Column(Integer, primary_key=True, autoincrement=True)
    emp_id = Column(String(50), ForeignKey("employees.emp_id"), nullable=False)
    date = Column(Date, nullable=False, index=True)
    status = Column(String(20), nullable=False, default="Absent")
    check_in = Column(Time, nullable=True)
    check_out = Column(Time, nullable=True)
    comments = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    employee = relationship("Employee", back_populates="attendance_records")

    __table_args__ = (
        UniqueConstraint("emp_id", "date", name="uq_emp_date"),
        Index("ix_attendance_emp_date", "emp_id", "date"),
    )


class UploadLog(Base):
    __tablename__ = "upload_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    filename = Column(String(255), nullable=False)
    uploaded_at = Column(DateTime(timezone=True), server_default=func.now())
    total_rows = Column(Integer, default=0)
    new_employees = Column(Integer, default=0)
    inserted_attendance = Column(Integer, default=0)
    updated_attendance = Column(Integer, default=0)
    error_rows = Column(Integer, default=0)
    errors_json = Column(Text, nullable=True)


class UserProfile(Base):
    __tablename__ = "user_profiles"

    account_key = Column(String(255), primary_key=True, index=True)
    full_name = Column(String(200), nullable=True)
    employee_id = Column(String(50), nullable=True)
    email = Column(String(255), nullable=True)
    phone = Column(String(50), nullable=True)
    dob = Column(Date, nullable=True)
    gender = Column(String(30), nullable=True)
    department = Column(String(120), nullable=True)
    designation = Column(String(120), nullable=True)
    reporting_manager = Column(String(200), nullable=True)
    location = Column(String(200), nullable=True)
    joining_date = Column(Date, nullable=True)
    photo_url = Column(String(500), nullable=True)
    notification_preferences = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class ActivityNotification(Base):
    __tablename__ = "activity_notifications"

    id = Column(Integer, primary_key=True, autoincrement=True)
    source_key = Column(String(255), unique=True, nullable=False, index=True)
    account_key = Column(String(255), nullable=True, index=True)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    activity_type = Column(String(50), nullable=False)
    owner = Column(String(200), nullable=True)
    priority = Column(String(20), nullable=True)
    status = Column(String(50), nullable=True)
    due_at = Column(DateTime(timezone=True), nullable=True)
    meeting_id = Column(String(100), nullable=True)
    related_path = Column(String(255), nullable=True)
    is_read = Column(Integer, default=0)
    is_dismissed = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class OutlookConnection(Base):
    __tablename__ = "outlook_connections"

    account_key = Column(String(255), primary_key=True, index=True)
    access_token = Column(Text, nullable=True)
    refresh_token = Column(Text, nullable=True)
    expires_at = Column(Integer, nullable=True)
    email = Column(String(255), nullable=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now(), server_default=func.now())


class EmployeeFeedbackTask(Base):
    __tablename__ = "employee_feedback_tasks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    emp_id = Column(String(50), ForeignKey("employees.emp_id", ondelete="CASCADE"), nullable=False, index=True)
    mentor_name = Column(String(200), nullable=True)
    month = Column(String(7), nullable=False, index=True)
    feedback = Column(Text, nullable=True)
    status = Column(String(20), nullable=False, default="Pending")
    due_date = Column(Date, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    __table_args__ = (
        UniqueConstraint("emp_id", "month", name="uq_feedback_employee_month"),
    )
