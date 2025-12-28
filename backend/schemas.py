from pydantic import BaseModel
from typing import Optional
from datetime import datetime

class PatientCreate(BaseModel):
    id: str
    nhs_pseudo_id: str
    given_name: str
    family_name: str
    birth_date: str
    sex: str

class ObservationCreate(BaseModel):
    id: str
    patient_id: str
    code: str
    value_num: Optional[float] = None
    value_text: Optional[str] = None
    unit: Optional[str] = None
    effective_time: Optional[datetime] = None
    source: str = "manual"

class MedicationRequestCreate(BaseModel):
    id: str
    patient_id: str
    medication: str
    dose: str
    status: str = "active"

class VitalStreamCreate(BaseModel):
    patient_id: str
    code: str
    value_num: float
    unit: str = ""
    source: str = "wearable"

class WhatIfRequest(BaseModel):
    patient_id: str
    intervention: str  # beta_blocker_up, salt_reduction, activity_up
