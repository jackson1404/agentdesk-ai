import test from 'node:test'
import assert from 'node:assert/strict'
import { getChatStatusInfo, getStageLabel } from './chatUtils.js'

test('clarification is not represented as a successful response', () => {
  assert.equal(getChatStatusInfo('needs_clarification').tone, 'warning')
  assert.equal(getChatStatusInfo('not_implemented').label, 'Coming later')
})

test('trace events keep user-readable names', () => {
  assert.equal(getStageLabel('intent_classification'), 'Intent classification')
  assert.equal(getStageLabel('carrier_lookup'), 'Carrier lookup')
  assert.equal(getStageLabel('parallel_dispatch'), 'Parallel worker dispatch')
  assert.equal(getStageLabel('support_policy_worker'), 'Support policy worker')
  assert.equal(getStageLabel('policy_retrieval'), 'Policy RAG retrieval')
})
