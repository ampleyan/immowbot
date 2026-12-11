// Single definition of the review Status vocabulary (see CONTEXT.md). Backend twin: src/buyer/statuses.py.
export const PIPELINE_STATUSES = ['Interested', 'Contacted', 'Visit planned', 'Offer', 'On hold', 'Rejected']
export const WORKFLOW_STATUSES = ['New', ...PIPELINE_STATUSES]
export const ACTIVE_STATUSES = ['Interested', 'Contacted', 'Visit planned', 'Offer', 'On hold']
export const LIKED_STATUSES = ['Interested', 'Contacted', 'Visit planned', 'Offer']
