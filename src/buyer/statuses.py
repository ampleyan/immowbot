"""Single definition of the review Status vocabulary. Frontend twin: frontend/src/statuses.js."""
PIPELINE_STATUSES = ("Interested", "Contacted", "Visit planned", "Offer", "On hold", "Rejected")
WORKFLOW_STATUSES = ("New", *PIPELINE_STATUSES)
LIKED_STATUSES = frozenset(("Interested", "Contacted", "Visit planned", "Offer"))
