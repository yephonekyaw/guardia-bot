# Abstract

Guardia Bot is a human-centered Telegram chatbot designed to support patients and caregivers in understanding and managing medical information beyond the clinical setting. After hospital stays, outpatient consultations, or routine check-ups, individuals are often provided with dense and technical medical documentation that can be difficult to interpret without formal training. Guardia Bot addresses this gap by transforming structured medical documents—such as radiology reports, laboratory results, discharge summaries, prescriptions, clinical visit notes, and chronic disease monitoring reports—into clear explanations, personalized care guidance, and organized digital health records.

Built on MedGemma and Google’s HAI-DEF ecosystem, Guardia Bot employs an agentic workflow architecture that classifies, extracts, validates, and structures medical data before generating grounded, safety-aware responses. By combining structured health record storage with contextual reasoning, the system ensures that outputs remain explainable, document-based, and patient-centered.

Through this approach, Guardia Bot aims to reduce cognitive overload, improve health literacy, and empower patients and caregivers to make informed decisions about ongoing care—regardless of prior medical knowledge.

# Problem Statement

During and after clinical encounters—including hospital admissions, outpatient visits, and routine health screenings—patients and caregivers are frequently presented with large volumes of complex medical information within a limited timeframe. This phenomenon, often described as information overload or a clinical “data dump,” imposes significant cognitive demands on individuals who may lack medical training or familiarity with medical terminology.

Research indicates that patients commonly forget between 40–80% of medical information provided during consultations, and nearly half of the information retained may be inaccurate or misunderstood ([Kessels, 2003](https://journals.sagepub.com/doi/10.1177/014107680309600504)). In addition, limited health literacy has been strongly associated with poorer health outcomes, reduced adherence to treatment plans, and increased hospitalization rates ([Berkman et al., 2011](https://www.acpjournals.org/doi/10.7326/0003-4819-155-2-201107190-00005)). The Institute of Medicine has further highlighted health literacy as a critical determinant of patient safety and healthcare equity ([Institute of Medicine, 2004](https://www.scirp.org/reference/referencespapers?referenceid=1336929)).

When discharge summaries, laboratory reports, imaging findings, and prescriptions are not clearly understood, patients and caregivers may struggle to determine:

- What condition has been diagnosed
- Which instructions are most critical
- How medications should be taken
- When follow-up care is required
- What warning signs warrant urgent medical attention

As a result, misunderstandings can lead to medication errors, missed red flags, delayed follow-up appointments, and avoidable readmissions. There is a clear need for a system that bridges the gap between clinical documentation and patient comprehension in a structured, reliable, and personalized manner.

# Solution

Guardia Bot reimagines the post-consultation experience by transforming the clinical “data dump” into structured, personalized, and actionable guidance.

Rather than replacing medical professionals, Guardia Bot acts as a digital caregiver companion that helps patients and caregivers interpret, organize, and revisit their health information over time.

Guardia Bot provides:

### 1. Clear, Patient-Friendly Explanations

It converts medical terminology from radiology reports, laboratory results, discharge summaries, and clinical notes into plain-language explanations grounded directly in the uploaded document.

### 2. Personalized Care Guidance

Based on extracted diagnoses, laboratory trends, medications, and follow-up instructions, Guardia Bot generates tailored reminders and supportive guidance aligned with the patient’s documented condition.

### 3. Organized Digital Health Records

All uploaded documents are transformed into structured health data, enabling users to:

- Track conditions longitudinally
- Monitor laboratory trends
- Manage medication schedules
- Review discharge instructions
- Share structured summaries when needed

Through a modular agent-based architecture—consisting of document classification, schema-based extraction, structured storage, and safety-aware reasoning—Guardia Bot ensures that responses remain grounded in verified user data rather than speculative inference.

By prioritizing clarity, continuity, and safety, Guardia Bot empowers patients and caregivers to navigate healthcare information with confidence and sustained understanding.

# Impact

Guardia Bot reduces the gap between medical information delivery and patient understanding by transforming complex clinical documents into clear, personalized guidance.

### 1. Better Understanding, Better Decisions

Patients and caregivers receive plain-language explanations of diagnoses, test results, and care instructions. This improves confidence, supports shared decision-making, and reduces confusion after clinical visits.

### 2. Safer Care at Home

By organizing medications, follow-up timelines, and warning signs into structured summaries, Guardia Bot helps reduce medication errors, missed appointments, and delayed responses to symptoms.

### 3. Continuous Health Organization

Instead of isolated documents, users gain a structured health record that tracks conditions, lab trends, and care plans over time — enabling more proactive and informed self-care.

### 4. Scalable Digital Support

Delivered through Telegram and capable of processing common medical documents, Guardia Bot provides accessible, low-barrier support that can scale across populations without requiring hospital integration.

# Target Users

- Patients with chronic or acute conditions
- Family caregivers managing complex medical information
- Non-medical professionals

# Architecture Diagram

![](https://www.googleapis.com/download/storage/v1/b/kaggle-user-content/o/inbox%2F18564920%2F41a5f5671c5fd71264dda623b5761f8a%2FGuardia%20Bot.drawio.png?generation=1771313501183477&alt=media)

# Evaluation Strategy

# Privacy, Safety and Ethic
