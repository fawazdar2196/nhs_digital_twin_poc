from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy.orm import Session

from db import Base, engine, get_db
from models import Patient, Observation, MedicationRequest, AuditLog, VitalStream
from schemas import PatientCreate, ObservationCreate, MedicationRequestCreate, VitalStreamCreate, WhatIfRequest



app = FastAPI(title="NHS Digital Twin Prototype")

Base.metadata.create_all(bind=engine)

def audit(db, action, resource_type="", resource_id="", detail="", actor="prototype_user"):
    db.add(AuditLog(
        actor=actor,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        detail=detail
    ))
    db.commit()

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/fhir/Patient")
def create_patient(payload: PatientCreate, db: Session = Depends(get_db)):
    if db.get(Patient, payload.id):
        raise HTTPException(409, "Patient already exists")

    patient = Patient(**payload.model_dump())
    db.add(patient)
    db.commit()

    audit(db, "CREATE_PATIENT", "Patient", payload.id)
    return {"created": True, "id": payload.id}

@app.post("/fhir/Observation")
def create_observation(payload: ObservationCreate, db: Session = Depends(get_db)):
    if not db.get(Patient, payload.patient_id):
        raise HTTPException(404, "Patient not found")

    if db.get(Observation, payload.id):
        raise HTTPException(409, "Observation already exists")

    obs = Observation(**payload.model_dump())
    db.add(obs)
    db.commit()

    audit(db, "CREATE_OBSERVATION", "Observation", payload.id)
    return {"created": True, "id": payload.id}

@app.post("/fhir/MedicationRequest")
def create_medication(payload: MedicationRequestCreate, db: Session = Depends(get_db)):
    if not db.get(Patient, payload.patient_id):
        raise HTTPException(404, "Patient not found")

    if db.get(MedicationRequest, payload.id):
        raise HTTPException(409, "Medication already exists")

    med = MedicationRequest(**payload.model_dump())
    db.add(med)
    db.commit()

    audit(db, "CREATE_MEDICATION_REQUEST", "MedicationRequest", payload.id)
    return {"created": True, "id": payload.id}

@app.get("/twin/hf/{patient_id}")
def heart_failure_twin(patient_id: str, db: Session = Depends(get_db)):
    patient = db.get(Patient, patient_id)
    if not patient:
        raise HTTPException(404, "Patient not found")

    obs = db.query(Observation).filter(
        Observation.patient_id == patient_id
    ).all()

    hr = next((o.value_num for o in obs if o.code == "heart-rate"), None)
    sbp = next((o.value_num for o in obs if o.code == "systolic-bp"), None)

    risk = 0.2
    if hr and hr > 95:
        risk += 0.25
    if sbp and sbp < 100:
        risk += 0.25

    return {
        "patient_id": patient_id,
        "risk_score": round(min(risk, 0.95), 2),
        "signals": {"heart_rate": hr, "systolic_bp": sbp},
    }

from datetime import datetime, timedelta
import random
import time

@app.post("/stream/vital")
def ingest_vital(payload: VitalStreamCreate, db: Session = Depends(get_db)):
    if not db.get(Patient, payload.patient_id):
        raise HTTPException(404, "Patient not found")

    row = VitalStream(
        time=datetime.utcnow(),
        patient_id=payload.patient_id,
        code=payload.code,
        value_num=float(payload.value_num),
        unit=payload.unit,
        source=payload.source,
    )
    db.add(row)
    db.commit()
    audit(db, "INGEST_VITAL_STREAM", "VitalStream", payload.patient_id, detail=f"{payload.code}={payload.value_num}{payload.unit}")
    return {"ok": True}


@app.get("/stream/{patient_id}/latest")
def latest_stream(patient_id: str, limit: int = 50, db: Session = Depends(get_db)):
    if not db.get(Patient, patient_id):
        raise HTTPException(404, "Patient not found")

    rows = (
        db.query(VitalStream)
        .filter(VitalStream.patient_id == patient_id)
        .order_by(VitalStream.time.desc())
        .limit(limit)
        .all()
    )
    return [
        {"time": r.time, "code": r.code, "value_num": r.value_num, "unit": r.unit, "source": r.source}
        for r in rows
    ]


@app.get("/simulate/{patient_id}")
def simulate_stream(patient_id: str, seconds: int = 30, db: Session = Depends(get_db)):
    """
    Simple simulator: inserts heart-rate + systolic-bp every 2 seconds for N seconds.
    Use this for both HF + AF MVP.
    """
    if not db.get(Patient, patient_id):
        raise HTTPException(404, "Patient not found")

    start = time.time()
    inserted = 0

    while time.time() - start < seconds:
        hr = random.randint(70, 130)
        sbp = random.randint(85, 140)

        t = datetime.utcnow()
        db.add(VitalStream(time=t, patient_id=patient_id, code="heart-rate", value_num=hr, unit="bpm", source="wearable"))
        db.add(VitalStream(time=t + timedelta(milliseconds=1), patient_id=patient_id, code="systolic-bp", value_num=sbp, unit="mmHg", source="wearable"))
        db.commit()

        inserted += 2
        time.sleep(2)

    audit(db, "SIMULATE_STREAM", "VitalStream", patient_id, detail=f"seconds={seconds}, inserted={inserted}")
    return {"ok": True, "inserted_points": inserted}


from datetime import datetime, timedelta

@app.get("/twin/hf/{patient_id}/trajectory")
def hf_trajectory(patient_id: str, minutes: int = 60, db: Session = Depends(get_db)):
    if not db.get(Patient, patient_id):
        raise HTTPException(status_code=404, detail="Patient not found")

    since = datetime.utcnow() - timedelta(minutes=minutes)

    rows = (
        db.query(VitalStream)
        .filter(VitalStream.patient_id == patient_id, VitalStream.time >= since)
        .order_by(VitalStream.time.asc())
        .all()
    )

    latest_hr = None
    latest_sbp = None
    out = []

    for r in rows:
        if r.code == "heart-rate":
            latest_hr = r.value_num
        elif r.code == "systolic-bp":
            latest_sbp = r.value_num

        risk = 0.20
        if latest_hr is not None and latest_hr > 95:
            risk += 0.25
        if latest_sbp is not None and latest_sbp < 100:
            risk += 0.25

        risk = min(0.95, max(0.05, risk))

        if latest_hr is not None and latest_sbp is not None:
            out.append({
                    "time": r.time,
                    "hr": latest_hr,
                    "sbp": latest_sbp,
                    "risk": round(risk, 2),
    })


    audit(db, "RUN_TWIN_HF_TRAJECTORY", "Twin", patient_id, detail=f"minutes={minutes}, points={len(out)}")
    return {"patient_id": patient_id, "window_minutes": minutes, "trajectory": out}


@app.get("/twin/af/{patient_id}/risk")
def af_risk(patient_id: str, minutes: int = 60, db: Session = Depends(get_db)):
    if not db.get(Patient, patient_id):
        raise HTTPException(status_code=404, detail="Patient not found")

    since = datetime.utcnow() - timedelta(minutes=minutes)

    rows = (
        db.query(VitalStream)
        .filter(
            VitalStream.patient_id == patient_id,
            VitalStream.time >= since,
            VitalStream.code == "heart-rate",
        )
        .order_by(VitalStream.time.asc())
        .all()
    )

    hr = [r.value_num for r in rows if r.value_num is not None]
    if len(hr) < 3:
        return {"patient_id": patient_id, "window_minutes": minutes, "af_recurrence_risk": None, "detail": "Not enough HR points"}

    diffs = [abs(hr[i] - hr[i - 1]) for i in range(1, len(hr))]
    avg_hr = sum(hr) / len(hr)
    avg_var = sum(diffs) / len(diffs)

    risk = 0.25
    if avg_hr > 110:
        risk += 0.25
    if avg_var > 12:
        risk += 0.20

    risk = min(0.95, max(0.05, risk))
    audit(db, "RUN_TWIN_AF_RISK", "Twin", patient_id, detail=f"avg_hr={avg_hr:.1f}, avg_var={avg_var:.1f}, risk={risk:.2f}")

    return {
        "patient_id": patient_id,
        "window_minutes": minutes,
        "af_recurrence_risk": round(risk, 2),
        "signals": {"avg_hr": round(avg_hr, 1), "avg_hr_variability": round(avg_var, 1)},
    }

@app.post("/twin/whatif")
def what_if(payload: WhatIfRequest, db: Session = Depends(get_db)):
    if not db.get(Patient, payload.patient_id):
        raise HTTPException(status_code=404, detail="Patient not found")

    rows = (
        db.query(VitalStream)
        .filter(VitalStream.patient_id == payload.patient_id)
        .order_by(VitalStream.time.desc())
        .limit(300)
        .all()
    )

    hr = next((r.value_num for r in rows if r.code == "heart-rate" and r.value_num is not None), None)
    sbp = next((r.value_num for r in rows if r.code == "systolic-bp" and r.value_num is not None), None)

    if hr is None or sbp is None:
        raise HTTPException(status_code=400, detail="Not enough stream data")

    hr = float(hr)
    sbp = float(sbp)

    new_hr, new_sbp = hr, sbp

    if payload.intervention == "beta_blocker_up":
        new_hr = max(50.0, new_hr - 15.0)
    elif payload.intervention == "activity_up":
        new_hr = max(50.0, new_hr - 8.0)
    elif payload.intervention == "salt_reduction":
        new_sbp = max(80.0, new_sbp - 8.0)
    else:
        raise HTTPException(status_code=400, detail="Unknown intervention")

    def hf_risk(h, s):
        # smooth scoring MVP (always responds to changes)
        r = 0.15

        if h > 80:
            r += min(0.35, (h - 80) / 100)   # up to +0.35

        if s < 110:
            r += min(0.35, (110 - s) / 80)   # up to +0.35

        return round(min(0.95, max(0.05, r)), 2)

    before = hf_risk(hr, sbp)
    after = hf_risk(new_hr, new_sbp)

    audit(db, "RUN_WHATIF", "Twin", payload.patient_id, detail=f"{payload.intervention}: {before}->{after}")

    return {
        "patient_id": payload.patient_id,
        "intervention": payload.intervention,
        "before": {"hr": hr, "sbp": sbp, "hf_risk": before},
        "after": {"hr": new_hr, "sbp": new_sbp, "hf_risk": after},
    }


