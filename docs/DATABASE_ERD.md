# Database ER diagram (Mermaid – editable)

The diagram shows the application relationships and selected fields.

```mermaid
erDiagram
    User ||--o| EmployeeProfile : has
    User ||--o{ InterviewerExpertise : has
    User ||--o{ InterviewerInvitation : "invited via"
    Customer ||--o{ CustomerContact : has
    Customer ||--o{ JobRequisition : owns
    JobRole ||--o{ JobRequisition : classifies
    JobRole ||--o{ EvaluationTemplate : "templates for"
    EvaluationTemplate ||--o{ EvaluationTemplateVersion : versions
    EvaluationTemplateVersion ||--o{ TemplateCompetency : contains
    Competency ||--o{ TemplateCompetency : "used in"
    EvaluationTemplate ||--o{ JobRequisition : "selected by"
    JobRequisition ||--o{ InterviewRound : defines
    JobRequisition ||--o{ CandidateApplication : receives
    JobRequisition ||--o{ CandidateInvitation : "invites for"
    Candidate ||--o{ CandidateApplication : applies
    CandidateApplication ||--o{ CandidateResume : has
    CandidateApplication ||--o{ CandidateInvitation : "created by"
    CandidateApplication ||--o{ InterviewAssignment : has
    CandidateApplication ||--o{ InterviewSchedule : has
    InterviewRound ||--o{ CandidateRound : configures
    EvaluationTemplateVersion ||--o{ InterviewRound : "pinned version"
    CandidateApplication ||--o{ CandidateRound : follows
    CandidateRound ||--o{ RoundDecision : records
    User ||--o{ RoundDecision : reviews
    InterviewRound ||--o{ InterviewAssignment : "round of"
    InterviewSchedule ||--o{ InterviewAssignment : schedules
    User ||--o{ InterviewAssignment : interviews
    InterviewAssignment ||--o| InterviewFeedback : "one feedback"
    EvaluationTemplateVersion ||--o{ InterviewFeedback : "evaluated with"
    InterviewFeedback ||--o{ CompetencyRating : rates
    TemplateCompetency ||--o{ CompetencyRating : "rated as"
    InterviewFeedback ||--o{ FeedbackRevision : "previous versions"
    CandidateApplication ||--o{ ConsolidatedAssessment : versions
    ConsolidatedAssessment ||--o| FinalRecommendation : "human decision"
    ConsolidatedAssessment ||--o{ AssessmentApproval : history
    ConsolidatedAssessment ||--o{ GeneratedReport : "source of"
    GeneratedReport ||--o{ ReportDelivery : delivered
    GeneratedReport ||--o{ ReportAccessToken : "secure links"
    CustomerContact ||--o{ ReportDelivery : receives
    User ||--o{ Notification : receives
    EmailQueue ||--o{ EmailDeliveryLog : attempts
    User ||--o{ AuditLog : performs

    User {
        bigint id PK
        string email UK
        string role
        bool can_approve_assessments
        bool can_manage_templates
        bool can_authorize_delivery
        bool is_active
    }
    Candidate {
        bigint id PK
        string reference UK
        string email UK
        string full_name
        string phone
        decimal total_experience_years
    }
    CandidateApplication {
        bigint id PK
        string reference UK
        fk candidate
        fk requisition
        string status
        string interview_status
        string registration_method
        fk panel_lead
    }
    CandidateInvitation {
        bigint id PK
        string email
        string token_hash UK
        string status
        datetime expires_at
        fk application
        fk replaced_by
    }
    InterviewerInvitation {
        bigint id PK
        string email
        string token_hash UK
        string status
        datetime expires_at
        fk user
    }
    CandidateRound {
        bigint id PK
        fk application
        fk round
        string status
        datetime opened_at
        datetime finished_at
        int revision
    }
    RoundDecision {
        bigint id PK
        fk stage
        fk reviewer
        string previous_status
        string status
        string justification
        string customer_summary
        datetime created_at
        int revision
    }
    InterviewAssignment {
        bigint id PK
        fk application
        fk round
        fk interviewer
        fk schedule
        datetime feedback_due_at
        bool is_active
    }
    InterviewFeedback {
        bigint id PK
        fk assignment UK
        fk template_version
        string status
        int version
        datetime submitted_at
        string recommendation
    }
    CompetencyRating {
        bigint id PK
        fk feedback
        fk template_competency
        smallint rating "NULL = N/A"
    }
    ConsolidatedAssessment {
        bigint id PK
        fk application
        int version
        string status
        bool is_current
        json data
        json approved_snapshot
    }
    GeneratedReport {
        bigint id PK
        fk application
        fk assessment
        string report_type
        int version
        string file
        string status
    }
    EmailQueue {
        bigint id PK
        string template_key
        string to_email
        string dedupe_key UK
        string status
        int retry_count
        datetime scheduled_at
    }
    AuditLog {
        bigint id PK
        fk user
        string action
        string object_type
        string object_id
        bigint related_application_id
        json detail
    }
    ApplicationSettings {
        int id PK "singleton = 1"
    }
    ReminderRule {
        bigint id PK
        string code UK
        int offset_hours
        int repeat_every_hours
        int max_occurrences
    }
```

## Key constraints
| Constraint | Purpose |
|---|---|
| `Candidate.email` unique | one person record; duplicates detected on email/phone/name |
| `uniq_candidate_requisition` | a candidate applies once per requisition (multiple requisitions allowed) |
| `uniq_live_round_sequence` | unique active sequence per requisition outside quarantined legacy conflicts |
| `uniq_candidate_round`, `one_open_round` | one row per application and round, at most one open round |
| `one_decision_per_revision`, `one_terminal_decision` | prevent repeated and conflicting decisions |
| `uniq_active_assignment` (partial, `is_active=true`) | no duplicate active interviewer per round |
| `InterviewFeedback.assignment` one-to-one | prevents duplicate feedback submissions |
| `uniq_feedback_competency` | one rating per competency per feedback |
| `uniq_current_assessment` (partial, `is_current=true`) | exactly one current assessment per application |
| `uniq_template_version`, `uniq_report_version`, `uniq_feedback_revision` | versioning integrity |
| `EmailQueue.dedupe_key` unique | prevents duplicate email jobs/reminders |
| `token_hash` unique (invitations, report tokens) | only SHA-256 hashes stored, never raw tokens |
| `on_delete=PROTECT` on business FKs | historical records cannot be deleted accidentally |

Files (resumes, reports) are stored under `PRIVATE_MEDIA_ROOT`; PostgreSQL stores their path, size, SHA-256 and page count.
