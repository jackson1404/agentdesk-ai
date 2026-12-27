import test from 'node:test'
import assert from 'node:assert/strict'
import { getChatStatusInfo, getStageLabel } from './chatUtils.js'

test('ticket statuses distinguish pending from creation and cancellation', () => {
  assert.equal(getChatStatusInfo('ticket_awaiting_confirmation').tone, 'warning')
  assert.equal(getChatStatusInfo('ticket_created').tone, 'success')
  assert.equal(getChatStatusInfo('ticket_cancelled').label, 'Draft cancelled')
})

test('prompt chaining stages are named for the inspector', () => {
  assert.equal(getStageLabel('ticket_extraction'), 'Ticket detail extraction')
  assert.equal(getStageLabel('ticket_validation'), 'Ticket validation')
  assert.equal(getStageLabel('ticket_confirmation'), 'Customer confirmation')
})

test('order discovery pauses before drafting and exposes trace steps', () => {
  assert.equal(getChatStatusInfo('ticket_awaiting_order_selection').tone, 'warning')
  assert.equal(getStageLabel('order_discovery'), 'Customer order discovery')
  assert.equal(getStageLabel('order_selection'), 'Customer order selection')
})

test('order selection posts only opaque selection and item IDs with the display message', async () => {
  const { sendChat } = await import('./api.js')
  const original = globalThis.fetch
  try {
    globalThis.fetch = async (url, options) => {
      assert.equal(url, '/api/chat')
      const payload = JSON.parse(options.body)
      assert.equal(payload.order_selection_id, 'selection-id')
      assert.equal(payload.selected_item_id, 'ORD-1003-1')
      assert.equal(payload.ticket_action, null)
      return new Response(JSON.stringify({ status: 'ticket_awaiting_confirmation' }), {headers: {'content-type': 'application/json'}})
    }
    assert.equal((await sendChat('Select purchase', null, null, null,
      {selection_id: 'selection-id', item_id: 'ORD-1003-1'})).status, 'ticket_awaiting_confirmation')
  } finally {
    globalThis.fetch = original
  }
})

test('orchestration continuation sends a token and explicit task/item IDs, not a new ticket action', async () => {
  const { sendChat } = await import('./api.js')
  const original = globalThis.fetch
  try {
    globalThis.fetch = async (_, options) => {
      const payload = JSON.parse(options.body)
      assert.equal(payload.orchestration_token, 'run-token')
      assert.equal(payload.orchestration_task_id, 't1')
      assert.equal(payload.orchestration_item_id, 'ORD-1003-1')
      assert.equal(payload.ticket_action, null)
      assert.equal(payload.order_selection_id, null)
      return new Response(JSON.stringify({status: 'draft_ready'}), {headers: {'content-type': 'application/json'}})
    }
    await sendChat('Select headphones', null, null, null, null, {token: 'run-token', task_id: 't1', item_id: 'ORD-1003-1'})
  } finally {
    globalThis.fetch = original
  }
})
