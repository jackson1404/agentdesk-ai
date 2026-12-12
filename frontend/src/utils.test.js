import test from 'node:test'
import assert from 'node:assert/strict'
import { buildInquiry, describeTool, getStatusInfo } from './utils.js'

test('labels unresolved investigations without promising success', () => {
  assert.equal(getStatusInfo('needs_review').label, 'Needs human review')
  assert.equal(getStatusInfo('timeout_error').tone, 'warning')
})

test('unknown statuses use a neutral label', () => {
  assert.equal(getStatusInfo('something_else').tone, 'neutral')
})

test('tool traces use readable names', () => {
  assert.equal(describeTool('carrier_lookup'), 'Carrier tracking')
  assert.equal(describeTool('lookup_timeout'), 'Timeout detected')
})

test('inquiry keeps its selected synthetic order and trims the text', () => {
  assert.deepEqual(buildInquiry('ORD-1002', '  Why the delay?  '), {
    orderId: 'ORD-1002', question: 'Why the delay?',
  })
})
