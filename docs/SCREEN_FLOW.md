# Screen flow

```mermaid
flowchart TD
    L[01 Login] -->|HR / Admin| HRD[06 HR Dashboard]
    L -->|Interviewer| ID[32 Interviewer Dashboard]
    L -->|Panel lead| PD[38 Panel Lead Dashboard]
    L --> FP[02 Forgot Password] --> RP[03 Reset Password]
    INVI[Email: interviewer invitation] --> ACT[04 Account Activation] --> L

    HRD --> CUS[07 Customers] --> REQ[08 Requisitions] --> REQF[09 Create/Edit Requisition]
    HRD --> IM[10 Interviewer Management] --> II[11 Invite Interviewer]
    IM --> IP[12 Interviewer Profile & Workload]
    HRD --> CM[13 Candidate Management] --> AC[14 Add Candidate]
    AC --> IC[15 Invite Candidate] --> IT[17 Invitation Tracking]
    AC --> MR[16 Manual Registration] --> CP[18 Candidate Profile]
    IC -. email .-> CRF[29 Candidate Registration Form] --> CRS[30 Registration Success]
    CRF -. used/expired/revoked .-> INV[31 Invalid Invitation]
    CP --> AI[19 Assign Interviewers] --> SI[20 Schedule Interview] --> CAL[21 Interview Calendar]
    HRD --> FT[22 Feedback Tracking]
    ID --> ACL[33 Assigned Candidates] --> ACP[34 Assigned Candidate Profile] --> EF[35 Evaluation Form]
    EF -->|Save draft| EF
    EF -->|Submit| FSC[36 Submission Confirmation] --> SAH[37 Submitted History]
    HRD --> RA[Round Approvals]
    PD --> RA
    FT --> RA
    RA --> RR[Round review]
    RR -->|Approve intermediate| AI
    RR -->|Hold and resume| RA
    RR -->|Clarify| EF
    RR -->|Reassess| SI
    RR -->|Final approval or rejection| CA[23 Consolidated Assessment]
    PD --> PR[39 Panel Review = 23 in panel mode]
    CA --> FA[24 Final Approval] --> RD[25 Reports Dashboard]
    RD --> IRP[26 Internal Preview]
    RD --> CRP[27 Customer Preview] --> DEL[28 Customer Delivery]
    HRD --> TM[40 Template Management] --> TB[41 Template Builder]
    HRD --> NC[42 Notification Center]
    HRD --> AS[43 Automation Settings]
    HRD --> EC[44 Email Configuration & Testing]
    HRD --> AH[45 Audit History]
    HRD --> AN[46 Analytics]
    HRD --> SA[47 System Administration]
    ANY((any)) --> ERR[48 403 / 404 / 500 / CSRF / Invalid invitation / Session expired]
```

## Screen → URL map
| # | Screen | URL name | Path |
|---|---|---|---|
| 01 | Login | `accounts:login` | `/accounts/login/` |
| 02 | Forgot password | `accounts:password_reset` | `/accounts/forgot-password/` |
| 03 | Reset password | `accounts:password_reset_confirm` | `/accounts/reset/<uid>/<token>/` |
| 04 | Interviewer activation | `accounts:activate` | `/accounts/activate/<token>/` |
| 05 | User profile | `accounts:profile` | `/accounts/profile/` |
| 06 | HR dashboard | `dashboard:hr` | `/dashboard/hr/` |
| 07 | Customers | `customers:list/create/detail/edit` | `/customers/…` |
| 08–09 | Requisitions | `requisitions:list/create/edit/detail` | `/requisitions/…` |
| 10, 12 | Interviewers / profile & workload | `interviewers:list/detail/edit` | `/interviewers/…` |
| 11 | Invite interviewer | `invitations:invite_interviewer` | `/invitations/interviewers/new/` |
| 13 | Candidates (+CSV export) | `candidates:list/export` | `/candidates/` |
| 14 | Add candidate | `candidates:add` | `/candidates/add/` |
| 15 | Invite candidate | `invitations:invite_candidate` | `/invitations/candidates/new/` |
| 16 | Manual registration | `candidates:manual` | `/candidates/add/manual/` |
| 17 | Invitation tracking | `invitations:candidate_list` | `/invitations/candidates/` |
| 18 | Candidate profile (tabs) | `candidates:detail` | `/candidates/<id>/` |
| 19 | Assign interviewers | `interviews:assign` | `/interviews/application/<id>/assign/` |
| 20 | Schedule interview | `interviews:schedule`, `edit_schedule` | `/interviews/application/<id>/schedule/` |
| 21 | Interview calendar | `interviews:calendar` | `/interviews/calendar/` |
| 22a | Round Approvals | `interviews:approvals` | `/interviews/approvals/` |
| 22b | Round review and POST decision | `interviews:review` | `/interviews/approvals/<stage-id>/` |
| 22 | Feedback tracking | `interviews:feedback_tracking` | `/interviews/feedback/` |
| 23, 39 | Consolidated assessment / panel review | `assessments:consolidated` | `/assessments/<id>/` |
| 24 | Final approval | `assessments:approve` | `/assessments/<id>/approve/` |
| 25 | Reports dashboard | `reports:dashboard`, `reports:application` | `/reports/` |
| 26–27 | Internal / customer preview | `reports:preview` | `/reports/application/<id>/preview/internal|customer/` |
| 28 | Customer delivery | `reports:deliver` | `/reports/application/<id>/deliver/` |
| 29–31 | Candidate portal | `invitations:register`, `register_success` | `/invitations/register/<token>/` |
| 32 | Interviewer dashboard | `dashboard:interviewer` | `/dashboard/interviewer/` |
| 33–34 | Assigned candidates / profile | `interviews:my_assignments`, `assigned_detail` | `/interviews/mine/` |
| 35 | Evaluation form | `evaluations:evaluate` | `/evaluations/assignment/<id>/evaluate/` |
| 36 | Submission confirmation | `evaluations:submitted` | `/evaluations/feedback/<id>/submitted/` |
| 37 | Submitted history | `evaluations:history`, `feedback_detail` | `/evaluations/history/` |
| 38 | Panel lead dashboard | `dashboard:panel` | `/dashboard/panel/` |
| 40–41 | Template management / builder | `evaluations:template_list`, `builder` | `/evaluations/templates/` |
| 42 | Notification center | `notifications:center` | `/notifications/` |
| 43 | Automation settings | `notifications:automation` | `/notifications/automation/` |
| 44 | Email configuration & logs | `notifications:email`, `email_logs` | `/notifications/email/` |
| 45 | Audit history | `audit:list` | `/audit/` |
| 46 | Analytics | `analytics:dashboard` | `/analytics/` |
| 47 | System administration | `core:system` | `/system/` |
| 48 | Error pages | handler403/404/500, CSRF view, `core:session_expired` | |
