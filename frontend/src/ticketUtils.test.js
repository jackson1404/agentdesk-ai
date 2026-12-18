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
