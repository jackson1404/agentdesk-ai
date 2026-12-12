export const STATUS_COPY = {
  draft_ready: { label: 'Draft ready', tone: 'success' },
  needs_review: { label: 'Needs human review', tone: 'warning' },
  timeout_error: { label: 'Lookup timed out', tone: 'warning' },
  model_unavailable: { label: 'Model unavailable', tone: 'warning' },
}

export function getStatusInfo(status) {
  return STATUS_COPY[status] ?? { label: 'Unknown status', tone: 'neutral' }
}

export function describeTool(tool) {
  const names = {
    order_lookup: 'Order record',
    carrier_lookup: 'Carrier tracking',
    warehouse_lookup: 'Warehouse',
    lookup_timeout: 'Timeout detected',
  }
  return names[tool] ?? tool.replaceAll('_', ' ')
}

export function buildInquiry(orderId, question) {
  return { orderId, question: question.trim() }
}
