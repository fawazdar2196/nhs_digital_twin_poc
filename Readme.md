NHS Digital Twin POC

A proof-of-concept NHS Digital Twin system demonstrating real-time physiological monitoring, risk modelling, and clinical decision simulation using a modern AI + data stack.

⚠️ This project is a research / demonstration prototype only and must not be used for real medical decisions.

🚀 Overview

This project simulates how a Digital Twin can support clinicians by:

Ingesting wearable vital signals (heart rate, blood pressure)

Storing them as time-series data

Computing Heart Failure (HF) and Atrial Fibrillation (AF) risk

Running “what-if” clinical interventions

Visualizing patient state using an interactive dashboard

✅ Key Features
Backend (FastAPI)

Create patients (FHIR-like schema)

Record observations & medications

Stream wearable vitals (HR, BP)

Simulate vitals automatically

Compute:

Heart Failure risk

AF recurrence risk

Generate trajectories over time

Run “what-if” interventions (e.g. beta blocker increase)

Database

PostgreSQL + TimescaleDB

Hypertables for time-series vitals

Indexed by patient + timestamp

Dashboard (Streamlit)

Patient selector

Real-time vitals table

Risk indicators (HF / AF)

Timeline view

Scenario simulator

Clinical narrative (doctor / nurse / AI assistant)

Live API-driven updates