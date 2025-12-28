from sqlalchemy import Column, String, DateTime, Integer, Float, ForeignKey, Text
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from db import Base

class Patient(Base):
    __tablename__ = "fhir_patient"
    id = Column(String, primary_key=True)
    nhs_pseudo_id = Column(String, unique=True, index=True)
    given_name = Column(String)
    family_name = Column(String)
    birth_date = Column(String)
    sex = Column(String)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class Encounter(Base):
    __tablename__ = "fhir_encounter"
    id = Column(String, primary_key=True)
    patient_id = Column(String, ForeignKey("fhir_patient.id"))
    status = Column(String)
    start_time = Column(DateTime(timezone=True), server_default=func.now())
    end_time = Column(DateTime(timezone=True))
    reason = Column(String)

class Observation(Base):
    __tablename__ = "fhir_observation"
    id = Column(String, primary_key=True)
    patient_id = Column(String, ForeignKey("fhir_patient.id"))
    code = Column(String)
    value_num = Column(Float)
    value_text = Column(String)
    unit = Column(String)
    effective_time = Column(DateTime(timezone=True), server_default=func.now())
    source = Column(String)

class MedicationRequest(Base):
    __tablename__ = "fhir_medication_request"
    id = Column(String, primary_key=True)
    patient_id = Column(String, ForeignKey("fhir_patient.id"))
    medication = Column(String)
    dose = Column(String)
    status = Column(String)
    authored_on = Column(DateTime(timezone=True), server_default=func.now())

class AuditLog(Base):
    __tablename__ = "audit_log"
    id = Column(Integer, primary_key=True)
    actor = Column(String)
    action = Column(String)
    resource_type = Column(String)
    resource_id = Column(String)
    detail = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
class VitalStream(Base):
    __tablename__ = "vital_stream"
    time = Column(DateTime(timezone=True), primary_key=True)
    patient_id = Column(String, primary_key=True, index=True)
    code = Column(String, primary_key=True, index=True)
    value_num = Column(Float, nullable=True)
    unit = Column(String, nullable=True)
    source = Column(String, default="wearable")

