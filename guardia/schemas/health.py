from enum import Enum
from typing import Optional, Dict, Any
from pydantic import BaseModel, Field


class DocumentType(str, Enum):
    RADIOLOGY_REPORT = "RADIOLOGY_REPORT"
    LABORATORY_TEST = "LABORATORY_TEST"
    DISCHARGE_SUMMARY = "DISCHARGE_SUMMARY"
    PRESCRIPTION = "PRESCRIPTION"
    CLINICAL_VISIT_NOTE = "CLINICAL_VISIT_NOTE"
    CHRONIC_DISEASE_MONITORING = "CHRONIC_DISEASE_MONITORING"
    UNKNOWN = "UNKNOWN"


class LabResult(BaseModel):
    test_name: str
    value: Optional[str] = None
    unit: Optional[str] = None
    reference_range: Optional[str] = None
    is_abnormal: Optional[bool] = None


class Medication(BaseModel):
    name: str
    dosage: Optional[str] = None
    frequency: Optional[str] = None
    duration: Optional[str] = None
    route: Optional[str] = None


class HealthRecord(BaseModel):
    document_type: DocumentType = DocumentType.UNKNOWN
    document_date: Optional[str] = None
    patient_name: Optional[str] = None
    physician_name: Optional[str] = None
    facility_name: Optional[str] = None

    primary_diagnosis: Optional[str] = None
    secondary_diagnoses: list[str] = Field(default_factory=list)
    clinical_findings: Optional[str] = None

    lab_results: list[LabResult] = Field(default_factory=list)
    medications: list[Medication] = Field(default_factory=list)

    follow_up_instructions: Optional[str] = None
    discharge_instructions: Optional[str] = None
    warning_signs: list[str] = Field(default_factory=list)

    # Radiology-specific
    imaging_modality: Optional[str] = None
    imaging_findings: Optional[str] = None
    radiology_impression: Optional[str] = None

    # Chronic disease monitoring
    monitored_condition: Optional[str] = None
    metrics: Dict[str, Any] = Field(default_factory=dict)

    extraction_notes: Optional[str] = None
