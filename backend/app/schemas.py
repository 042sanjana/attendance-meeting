"""
Pydantic schemas used for request/response validation.
"""
from pydantic import BaseModel, ConfigDict
from typing import Optional, List
from datetime import date as DateType,time as TimeType,datetime as DateTimeType


class AttendanceBase(BaseModel):
    date: DateType
    status: str
    check_in: Optional[TimeType] = None
    check_out: Optional[TimeType] = None
    comments: Optional[str] = None


class AttendanceOut(AttendanceBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    emp_id: str


class EmployeeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    emp_id: str
    name: str
    email: Optional[str] = None
    phone: Optional[str] = None
    dob: Optional[DateType] = None
    gender: Optional[str] = None
    department: Optional[str] = None
    designation: Optional[str] = None
    reporting_manager: Optional[str] = None
    location: Optional[str] = None
    joining_date: Optional[DateType] = None
    photo_url: Optional[str] = None


class EmployeeWithStats(EmployeeOut):
    latest_status: Optional[str] = None
    latest_date: Optional[DateType] = None
    present_count: int = 0
    absent_count: int = 0
    wfh_count: int = 0
    client_location_count: int = 0
    leave_count: int = 0
    total_records: int = 0


class EmployeeDetail(EmployeeOut):
    attendance: List[AttendanceOut] = []


class SummaryOut(BaseModel):
    total_employees: int
    present: int
    absent: int
    wfh: int
    client_location: int
    leave: int
    half_day: int
    date: Optional[str] = None


ALLOWED_STATUSES = ("Present", "Absent", "WFH", "Client Location", "Leave", "Half Day","Casual/Sick Leave", "Public Holiday", "Weekly Holiday","Earned Leave", "Compensatory Leave", "Optional Holiday")


class EmployeeCreate(BaseModel):
    emp_id: str
    name: str


class EmployeeUpdate(BaseModel):
    name: str
    email: Optional[str] = None
    phone: Optional[str] = None
    dob: Optional[DateType] = None
    gender: Optional[str] = None
    department: Optional[str] = None
    designation: Optional[str] = None
    reporting_manager: Optional[str] = None
    location: Optional[str] = None
    joining_date: Optional[DateType] = None
    photo_url: Optional[str] = None


class AttendanceCreate(BaseModel):
    emp_id: str
    date: DateType
    status: str
    check_in: Optional[TimeType] = None
    check_out: Optional[TimeType] = None
    comments: Optional[str] = None


class AttendanceUpdate(BaseModel):
    date: Optional[DateType] = None
    status: Optional[str] = None
    check_in: Optional[TimeType] = None
    check_out: Optional[TimeType] = None
    comments: Optional[str] = None


class UploadRowError(BaseModel):
    row: int
    reason: str
    data: Optional[dict] = None


class UploadResult(BaseModel):
    filename: str
    total_rows: int
    new_employees: int
    inserted_attendance: int
    updated_attendance: int
    error_rows: int
    errors: List[UploadRowError] = []
    preview_inserted: List[dict] = []
    preview_updated: List[dict] = []
    hierarchy_present: bool = False
    hierarchy_rows: int = 0
    hierarchy_inserted: int = 0
    hierarchy_errors: List[UploadRowError] = []


class ChartPoint(BaseModel):
    date: str
    present: int
    absent: int
    wfh: int
    client_location: int
    leave: int
    half_day: int
    casual_sick_leave: int
    public_holiday: int
    weekly_holiday: int
    optional_holiday: int
    earned_leave: int
    Compensatory_leave: int


class UserProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    account_key: str
    full_name: Optional[str] = None
    employee_id: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    dob: Optional[DateType] = None
    gender: Optional[str] = None
    department: Optional[str] = None
    designation: Optional[str] = None
    reporting_manager: Optional[str] = None
    location: Optional[str] = None
    joining_date: Optional[DateType] = None
    photo_url: Optional[str] = None
    notification_preferences: Optional[dict] = None


class UserProfileUpdate(BaseModel):
    full_name: Optional[str] = None
    employee_id: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    dob: Optional[DateType] = None
    gender: Optional[str] = None
    department: Optional[str] = None
    designation: Optional[str] = None
    reporting_manager: Optional[str] = None
    location: Optional[str] = None
    joining_date: Optional[DateType] = None
    photo_url: Optional[str] = None
    notification_preferences: Optional[dict] = None
