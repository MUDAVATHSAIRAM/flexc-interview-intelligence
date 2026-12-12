# HR user guide

## Daily start
Sign in → **HR dashboard**: live counts, the **HR action center** (approvals waiting, overdue feedback, candidates
needing interviewers, approved assessments ready for reports, failed invitations), upcoming interviews and recent activity.

## 1. Customers and requisitions
1. **Customers → Add customer**: name, authorised contact, email. Add extra authorised report recipients on the customer page.
2. **Job requisitions → Create requisition**: customer, job role, title, description, experience range, skills,
   **evaluation template** (only templates with a published version are listed), and status. In **Interview Process Configuration**, set the total and complete every numbered row. Choose a published version, panel minimum and reviewer authority. The first completed registration locks the process.

## 2. Interviewers
* **Interviewers → Invite interviewer**: employee email (domain restriction applies if configured), role
  (interviewer or panel lead), optional designation/expertise, validity. The employee activates via the email link.
* **Resend** invalidates the previous link. **Deactivate** disables access immediately and keeps all history
  (interviewers are never deleted). Reassign their pending work from **Feedback tracking**.
* The profile page shows expertise, active/pending/completed work, assignment history and activity.

## 3. Candidates
**Candidates → Add candidate** offers two options:
* **Invite through email** – choose requisition + validity, optional message. Track status in **Invitation tracking**
  (Pending, Sent, Used, Expired, Revoked, Delivery failed). Resend (old link stops working) or revoke.
* **Manual registration** – enter details and upload the PDF resume. Possible duplicates (same email, phone or name)
  are shown and must be confirmed; an existing email reuses the same candidate record.

The **candidate profile** tabs: Overview (details, workflow status changes, panel lead, confidential HR notes),
Resume (preview, versions, upload), Interview assignments, Feedback, Consolidated assessment, Reports, Activity history.

## 4. Assign and schedule
Only the current round can be assigned. Select a panel lead on the profile for lead-only reviews.
* **Assign interviewers**: round, one or more active interviewers (workload shown; rule-based recommendations on the
  right), feedback due date, optional focus competencies. Interviewers are notified by email + in-app.
* **Schedule interview**: date, start/end, time zone, mode, meeting link or location, notification preferences.
  The first valid evaluation submitted at or after the scheduled start marks the interview completed automatically, even if it finishes early. In **Interview calendar → Today and upcoming → Manage interview**, HR can optionally record completion after the interview takes place. The same screen supports rescheduling and cancellation.

## 5. Feedback tracking
Filter Pending / Draft / Overdue / Submitted. Send reminders, view submitted feedback, reassign pending interviews,
or **request correction** while other feedback is pending. Once the panel completes its evaluations, use Round Approvals. The earlier version stays available to reviewers.

## 6. Consolidated assessment and approval
Open **Interviews → Round Approvals**. Review the evidence, write a private justification and select a decision.
An approval unlocks the immediate next round. Rejection requires confirmation and terminates progression.
Use separate shared instructions to request clarification or a new interview. An authorized reviewer can resume a hold.
Only final-round approval or confirmed rejection enables final assessment approval. See the [walkthrough](SEQUENTIAL_INTERVIEWS.md).
The consolidated screen shows completion, competency comparison per interviewer, averages (N/A excluded), weighted
overall (with coverage check), disagreements, unassessed competencies and evidence by interviewer. Preliminary results
are clearly marked until the interview outcome is recorded.

**Final approval** (users with approval permission): adjust consolidated ratings, write the customer-facing profile
summary, strengths, areas of improvement and recommendation, choose Strong Hire / Hire / Hold / Reject, give the
mandatory justification and confirm. The system never decides on its own.

## 7. Reports and delivery
**Reports → candidate**: preview and generate the **internal** report (all evidence, internal comments, approval
history) and the **customer** report (approved content only, confidential footer, page numbers, original resume appended
when configured). Every generation is a new version. **Deliver to customer** (requires delivery permission): choose an
approved report, an authorised contact, edit the email, choose attachment or secure link, confirm. Delivery history is kept.
If an approval is reopened, earlier reports are invalidated and cannot be delivered.

## 8. Configuration
* **Evaluation templates**: create, duplicate, edit draft versions in the builder (competency, description, guidance,
  weight, mandatory, order, rating labels) and publish. Older versions are archived, never lost.
* **Automation**: invitation validity, reminder rules, retries, report delivery defaults, disagreement threshold and
  minimum weight coverage (administrators edit; HR can view).
* **Email logs**, **Audit history**, **Analytics**, **Notifications**.
