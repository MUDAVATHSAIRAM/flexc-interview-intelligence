"""Registry of email templates: key -> subject template.

Each key has templates/emails/<key>.html and templates/emails/<key>.txt.
Edit the subjects here and the bodies in the template files.
"""
EMAIL_SUBJECTS = {
    "round_update": "{event} · {candidate}",
    "candidate_invitation": "Complete your registration for {position} – FlexC",
    "candidate_confirmation": "We received your registration – FlexC ({reference})",
    "candidate_reminder": "Reminder: complete your FlexC registration for {position}",
    "candidate_invitation_expired": "Your FlexC registration link has expired",
    "interviewer_invitation": "You're invited to join FlexC Interview Intelligence",
    "interviewer_activated": "Your FlexC Interview Intelligence account is active",
    "interview_assignment": "New interview assignment: {candidate} ({round})",
    "interview_schedule_confirmation": "Interview scheduled: {position} – {date}",
    "interview_rescheduled": "Interview rescheduled: {position} – {date}",
    "interview_cancelled": "Interview cancelled: {position}",
    "interview_reminder": "Reminder: upcoming interview on {date}",
    "feedback_reminder": "Feedback pending: {candidate} ({round})",
    "feedback_submitted": "Feedback submitted: {candidate} by {interviewer}",
    "assessment_ready": "Assessment ready for approval: {candidate}",
    "assessment_approved": "Assessment approved: {candidate}",
    "customer_report": "Candidate assessment report: {candidate} – {position}",
    "registration_completed_hr": "Candidate registration completed: {candidate}",
    "correction_requested": "Feedback correction requested: {candidate}",
    "password_reset": "Reset your FlexC Interview Intelligence password",
    "test_email": "FlexC Interview Intelligence – test email",
}
