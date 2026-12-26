/** Browser calls only our FastAPI server. No LLM credentials belong in Vite. */
async function parseResponse(response) {
  const contentType = response.headers.get('content-type') || ''
  let body
  if (contentType.includes('application/json')) {
    body = await response.json()
  } else {
    body = { detail: await response.text() }
  }
  if (!response.ok) {
    const message = typeof body?.detail === 'string'
      ? body.detail
      : 'The request failed. Check that the FastAPI server is running.'
    throw new Error(message)
  }
  return body
}

export async function fetchOrders() {
  const response = await fetch('/api/orders')
  const body = await parseResponse(response)
  return body.orders
}

export async function fetchHealth() {
  const response = await fetch('/api/health')
  return parseResponse(response)
}

export async function investigateShipment({ orderId, question }) {
  const response = await fetch('/api/investigate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ order_id: orderId, question }),
  })
  return parseResponse(response)
}

export async function sendChat(message, contextOrderId = null, ticketAction = null, ticketDraftId = null, selection = null, orchestration = null) {
  const response = await fetch('/api/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      message,
      context_order_id: contextOrderId,
      ticket_action: ticketAction,
      ticket_draft_id: ticketDraftId,
      order_selection_id: selection?.selection_id ?? null,
      selected_item_id: selection?.item_id ?? null,
      orchestration_token: orchestration?.token ?? null,
      orchestration_task_id: orchestration?.task_id ?? null,
      orchestration_item_id: orchestration?.item_id ?? null,
    }),
  })
  return parseResponse(response)
}
