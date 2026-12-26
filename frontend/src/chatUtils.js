export const CHAT_STATUS = {
  partial_result: { label: "Partial results", tone: "warning" },
  draft_ready: { label: 'Response ready', tone: 'success' },
  needs_clarification: { label: 'Clarification needed', tone: 'warning' },
  needs_review: { label: 'Review required', tone: 'warning' },
  timeout_error: { label: 'Tool timeout', tone: 'warning' },
  model_unavailable: { label: 'Model unavailable', tone: 'warning' },
  not_implemented: { label: 'Coming later', tone: 'neutral' },
  ticket_awaiting_order_selection: { label: 'Select order', tone: 'warning' },
  ticket_awaiting_confirmation: { label: 'Confirm draft', tone: 'warning' },
  ticket_created: { label: 'Ticket created', tone: 'success' },
  ticket_cancelled: { label: 'Draft cancelled', tone: 'neutral' },
}

export function getChatStatusInfo(status) {
  return CHAT_STATUS[status] || { label: 'Unknown', tone: 'neutral' }
}

export function getStageLabel(stage) {
  const names = {
    orchestration_plan: 'Dynamic task planning',
    orchestration_worker: 'Orchestrator worker',
    orchestration_resume: 'Resume pending branches',
    orchestration_aggregation: 'Orchestrator aggregation',
    response_synthesis: 'Grounded response synthesis',
    request_validation: 'Request validation',
    intent_classification: 'Intent classification',
    entity_validation: 'Entity validation',
    workflow_dispatch: 'Python workflow dispatch',
    parallel_dispatch: 'Parallel worker dispatch',
    shipment_evidence_worker: 'Shipment evidence worker',
    support_policy_worker: 'Support policy worker',
    policy_retrieval: 'Policy RAG retrieval',
    parallel_aggregation: 'Evidence aggregation',
    order_lookup: 'Order lookup',
    carrier_lookup: 'Carrier lookup',
    warehouse_lookup: 'Warehouse lookup',
    lookup_timeout: 'Business tool timeout',
    response_draft: 'Response draft',
    ticket_extraction: 'Ticket detail extraction',
    order_discovery: 'Customer order discovery',
    order_selection: 'Customer order selection',
    ticket_validation: 'Ticket validation',
    ticket_draft: 'Ticket drafting',
    ticket_draft_storage: 'Save pending draft',
    ticket_confirmation: 'Customer confirmation',
  }
  return names[stage] || stage.replaceAll('_', ' ')
}
