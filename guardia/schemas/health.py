from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


class DocumentType(str, Enum):
    RADIOLOGY_REPORT = "RADIOLOGY_REPORT"
    LABORATORY_TEST = "LABORATORY_TEST"
    DISCHARGE_SUMMARY = "DISCHARGE_SUMMARY"
    PRESCRIPTION = "PRESCRIPTION"
    CLINICAL_VISIT_NOTE = "CLINICAL_VISIT_NOTE"
    CHRONIC_DISEASE_MONITORING = "CHRONIC_DISEASE_MONITORING"
    UNKNOWN = "UNKNOWN"


# ---------------------------------------------------------------------------
# RADIOLOGY_REPORT
# ---------------------------------------------------------------------------

class RadiologyDetails(BaseModel):
    modality: Optional[str] = None
    """Imaging modality: MRI, CT, X-Ray, Ultrasound, PET, Nuclear Medicine."""
    body_region: Optional[str] = None
    """Anatomical area imaged: Chest, Brain, Abdomen, Spine, Pelvis, etc."""
    clinical_indication: Optional[str] = None
    """Reason the scan was ordered."""
    technique: Optional[str] = None
    """Acquisition details: with/without contrast, scan protocol, sequences."""
    findings: Optional[str] = None
    """Full narrative of radiologist observations."""
    impression: Optional[str] = None
    """Radiologist's key conclusions and interpretation."""
    recommendation: Optional[str] = None
    """Suggested next steps: follow-up imaging, biopsy, clinical correlation."""
    comparison_study: Optional[str] = None
    """Prior study used for comparison, e.g. 'Compared to CT chest dated 2024-01-10'."""
    incidental_findings: list[str] = Field(default_factory=list)
    """Clinically significant findings unrelated to the primary indication."""
    is_critical: bool = False
    """True if the report was flagged as urgent or life-threatening."""


# ---------------------------------------------------------------------------
# LABORATORY_TEST
# ---------------------------------------------------------------------------

class LabResult(BaseModel):
    test_name: str
    value: Optional[str] = None
    unit: Optional[str] = None
    reference_range: Optional[str] = None
    is_abnormal: Optional[bool] = None
    is_critical: Optional[bool] = None
    """True if the value is dangerously outside the safe range."""


class LabTestDetails(BaseModel):
    panel_name: Optional[str] = None
    """e.g. Complete Blood Count, Basic Metabolic Panel, Lipid Panel, HbA1c."""
    collection_date: Optional[str] = None
    """ISO YYYY-MM-DD — may differ from the report date."""
    lab_name: Optional[str] = None
    results: list[LabResult] = Field(default_factory=list)
    """All individual test results in this report."""
    critical_values: list[str] = Field(default_factory=list)
    """Names of tests with critically abnormal values requiring urgent attention."""
    overall_interpretation: Optional[str] = None
    """Lab's or physician's summary comment on the panel as a whole."""


# ---------------------------------------------------------------------------
# DISCHARGE_SUMMARY
# ---------------------------------------------------------------------------

class FollowUpAppointment(BaseModel):
    provider: Optional[str] = None
    specialty: Optional[str] = None
    timeframe: Optional[str] = None
    """e.g. 'within 1 week', 'in 2 months', '2026-03-15'."""
    reason: Optional[str] = None


class DischargedMedication(BaseModel):
    name: str
    dosage: Optional[str] = None
    frequency: Optional[str] = None
    duration: Optional[str] = None
    route: Optional[str] = None
    is_new: Optional[bool] = None
    """True if this medication was started during the current admission."""


class DischargeSummaryDetails(BaseModel):
    admission_date: Optional[str] = None
    discharge_date: Optional[str] = None
    length_of_stay_days: Optional[int] = None
    admission_reason: Optional[str] = None
    discharge_diagnoses: list[str] = Field(default_factory=list)
    """Final diagnoses recorded at discharge."""
    procedures_performed: list[str] = Field(default_factory=list)
    """Surgeries, invasive procedures, or significant interventions."""
    hospital_course: Optional[str] = None
    """Narrative summary of what happened during the admission."""
    discharge_condition: Optional[str] = None
    """e.g. Stable, Improved, Fair, Critical."""
    discharge_medications: list[DischargedMedication] = Field(default_factory=list)
    """Complete medication list at the time of discharge."""
    medications_stopped: list[str] = Field(default_factory=list)
    """Medications discontinued during the admission."""
    follow_up_appointments: list[FollowUpAppointment] = Field(default_factory=list)
    activity_restrictions: Optional[str] = None
    diet_restrictions: Optional[str] = None
    wound_care_instructions: Optional[str] = None
    warning_signs: list[str] = Field(default_factory=list)
    """Symptoms that should prompt the patient to return to the ER."""


# ---------------------------------------------------------------------------
# PRESCRIPTION
# ---------------------------------------------------------------------------

class PrescribedMedication(BaseModel):
    name: str
    brand_name: Optional[str] = None
    dosage: Optional[str] = None
    form: Optional[str] = None
    """Dosage form: tablet, capsule, liquid, patch, inhaler, injection."""
    route: Optional[str] = None
    """Route: oral, topical, inhaled, subcutaneous, intravenous."""
    frequency: Optional[str] = None
    duration: Optional[str] = None
    quantity: Optional[str] = None
    refills: Optional[int] = None
    instructions: Optional[str] = None
    """Special instructions: 'Take with food', 'Avoid alcohol', 'Taper dose'."""
    warnings: list[str] = Field(default_factory=list)
    """Specific warnings or contraindications listed for this medication."""
    reason: Optional[str] = None
    """Condition or indication this medication is prescribed for."""


class PrescriptionDetails(BaseModel):
    prescriber_name: Optional[str] = None
    prescriber_specialty: Optional[str] = None
    prescription_date: Optional[str] = None
    medications: list[PrescribedMedication] = Field(default_factory=list)
    diagnosis_reason: Optional[str] = None
    """Overall clinical reason for this prescription set."""
    pharmacy_notes: Optional[str] = None


# ---------------------------------------------------------------------------
# CLINICAL_VISIT_NOTE
# ---------------------------------------------------------------------------

class VitalSigns(BaseModel):
    blood_pressure: Optional[str] = None
    """e.g. '120/80 mmHg'."""
    heart_rate: Optional[str] = None
    """e.g. '72 bpm'."""
    respiratory_rate: Optional[str] = None
    temperature: Optional[str] = None
    oxygen_saturation: Optional[str] = None
    weight: Optional[str] = None
    height: Optional[str] = None
    bmi: Optional[str] = None


class ActiveDiagnosis(BaseModel):
    name: str
    icd_code: Optional[str] = None
    status: Optional[str] = None
    """One of: 'new', 'chronic', 'resolved', 'under evaluation'."""


class ClinicalVisitDetails(BaseModel):
    visit_date: Optional[str] = None
    visit_type: Optional[str] = None
    """e.g. routine, urgent, follow-up, telehealth, new patient."""
    chief_complaint: Optional[str] = None
    """Primary reason the patient presented."""
    vital_signs: Optional[VitalSigns] = None
    diagnoses: list[ActiveDiagnosis] = Field(default_factory=list)
    clinical_assessment: Optional[str] = None
    """Physician's assessment and impression narrative."""
    treatment_plan: Optional[str] = None
    medications_prescribed: list[str] = Field(default_factory=list)
    """Names of medications ordered at this visit."""
    tests_ordered: list[str] = Field(default_factory=list)
    referrals: list[str] = Field(default_factory=list)
    follow_up_instructions: Optional[str] = None


# ---------------------------------------------------------------------------
# CHRONIC_DISEASE_MONITORING
# ---------------------------------------------------------------------------

class MonitoringMetric(BaseModel):
    metric_name: str
    """e.g. HbA1c, Systolic Blood Pressure, FEV1, eGFR, LDL Cholesterol."""
    value: Optional[str] = None
    unit: Optional[str] = None
    target_range: Optional[str] = None
    previous_value: Optional[str] = None
    """Value from the most recent prior measurement for trend comparison."""
    trend: Optional[str] = None
    """One of: 'improving', 'stable', 'worsening'."""


class ChronicDiseaseDetails(BaseModel):
    condition: Optional[str] = None
    """Primary chronic condition being monitored, e.g. Type 2 Diabetes, Hypertension."""
    monitoring_date: Optional[str] = None
    metrics: list[MonitoringMetric] = Field(default_factory=list)
    """All measurable parameters tracked for this condition."""
    medication_adherence: Optional[str] = None
    """Patient's reported adherence: 'Good', 'Partial', 'Poor'."""
    lifestyle_factors: Optional[str] = None
    """Brief note on diet, physical activity, smoking, alcohol."""
    complications_assessed: list[str] = Field(default_factory=list)
    """Complications that were screened or evaluated at this visit."""
    management_changes: list[str] = Field(default_factory=list)
    """Changes made to the treatment plan at this visit."""
    next_monitoring_date: Optional[str] = None
    specialist_recommendations: Optional[str] = None


# ---------------------------------------------------------------------------
# Root health record
# ---------------------------------------------------------------------------

class HealthRecord(BaseModel):
    # Common fields — always populated regardless of document type
    document_type: DocumentType = DocumentType.UNKNOWN
    document_date: Optional[str] = None
    """ISO YYYY-MM-DD."""
    patient_name: Optional[str] = None
    physician_name: Optional[str] = None
    facility_name: Optional[str] = None
    primary_finding: Optional[str] = None
    """One plain-language sentence summarising the single most important result.
    Used in the /records list view. Examples:
      - 'HbA1c 8.2% (above target of <7%)' for a lab test
      - 'No acute intracranial abnormality on non-contrast CT' for radiology
      - 'Discharged stable after 3-day admission for community-acquired pneumonia'
      - 'Metformin 500mg twice daily prescribed for Type 2 Diabetes'
    """
    extraction_notes: Optional[str] = None
    """Caveats about extraction quality, e.g. 'Poor scan quality, OCR used'."""

    # Type-specific details — exactly one field is populated; all others are None
    radiology: Optional[RadiologyDetails] = None
    lab_test: Optional[LabTestDetails] = None
    discharge: Optional[DischargeSummaryDetails] = None
    prescription: Optional[PrescriptionDetails] = None
    clinical_visit: Optional[ClinicalVisitDetails] = None
    chronic_monitoring: Optional[ChronicDiseaseDetails] = None
