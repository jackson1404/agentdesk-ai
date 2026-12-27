import { getChatStatusInfo, getStageLabel } from '../../chatUtils'

function Stat({ label, value }) {
  return <div className="inspector-stat"><span>{label}</span><strong>{value ?? '—'}</strong></div>
}

function RetrievalDetails({ diagnostics }) {
  if (!diagnostics) return null
  const score = (value) => typeof value === 'number' ? value.toFixed(3) : '—'
  const ranking = (rank, value) => rank == null ? '—' : `#${rank} · ${score(value)}`
  return (
    <div className="inspector-evidence">
      <h3>Policy retrieval</h3>
      <Stat label="Strategy" value={diagnostics.strategy.replaceAll('_', ' ')} />
      <Stat label="Active category chunks" value={diagnostics.corpus_count} />
      <Stat label="Selected evidence" value={diagnostics.selected_ids.length} />
      <Stat label="Reranker" value={diagnostics.reranker_model || 'Not called'} />
      <Stat label="Rerank cutoff" value={diagnostics.rerank_threshold} />
      {diagnostics.degraded && <p className="inspector-warning">Explicit lexical fallback: embedding unavailable.</p>}
      {diagnostics.reason_code && <Stat label="Retrieval reason" value={diagnostics.reason_code} />}
      {Object.entries(diagnostics.durations_ms || {}).map(([stage, ms]) =>
        <Stat key={stage} label={stage.replaceAll('_', ' ')} value={`${ms} ms`} />)}
      {(diagnostics.candidates || []).map(candidate => (
        <details className="json-details" key={candidate.chunk_id}>
          <summary>{candidate.selected ? 'Selected' : 'Excluded'} · {candidate.title}</summary>
          <Stat label="Vector" value={ranking(candidate.vector_rank, candidate.vector_score)} />
          <Stat label="BM25" value={ranking(candidate.bm25_rank, candidate.bm25_score)} />
          <Stat label="RRF" value={ranking(candidate.rrf_rank, candidate.rrf_score)} />
          <Stat label="Rerank" value={ranking(candidate.rerank_rank, candidate.rerank_score)} />
          {candidate.rejection && <Stat label="Reason" value={candidate.rejection} />}
        </details>
      ))}
    </div>
  )
}

export function RunInspector({ run, onClose }) {
  const status = run ? getChatStatusInfo(run.status) : null
  return (
    <aside className="inspector" id="run-inspector" aria-label="Run Inspector">
      <div className="inspector-head">
        <div><span className="eyebrow">EXECUTION OBSERVABILITY</span><h2>Run Inspector</h2></div>
        <button onClick={onClose} className="inspector-close" aria-label="Close Run Inspector">×</button>
      </div>
      {!run ? (
        <div className="inspector-empty">
          <div className="inspector-empty-icon">⌁</div>
          <strong>No execution selected</strong>
          <p>Send a message to see classification, workflow dispatch, tool lookups and model routes.</p>
        </div>
      ) : (
        <div className="inspector-body">
          <div className="inspector-summary">
            <span className={'message-status ' + status.tone}>{status.label}</span>
            <p>{run.intent?.replaceAll('_', ' ')}</p>
            <small>Run ID: {run.request_id?.slice(0, 8)}</small>
          </div>
          <div className="inspector-stats">
            <Stat label="Intent classifier" value={run.classification_provider} />
            <Stat label="Orchestrator" value={run.orchestration_provider || "Not called"} />
            <Stat label="Draft model" value={run.draft_provider || 'Not called'} />
            <Stat label="Ticket extraction" value={run.extraction_provider || 'Not called'} />
            <Stat label="Order" value={run.order_id} />
            <Stat label="Review flag" value={run.review_required ? 'Required' : 'No'} />
          </div>
          <div className="inspector-section-title">
            <h3>Execution timeline</h3>
            <span>{run.trace?.length || 0} steps</span>
          </div>
          <ol className="execution-timeline">
            {(run.trace || []).map((event, index) => (
              <li key={index} className={'execution-step ' + event.outcome}>
                <span className="timeline-dot">{event.outcome === 'success' ? '✓' : event.outcome === 'error' ? '!' : '·'}</span>
                <div>
                  <strong>{getStageLabel(event.stage)}</strong>
                  <p>{event.detail}</p>
                  {event.provider && <small>Provider: {event.provider}</small>}
                  {event.worker && (
                    <small className="parallel-worker-meta">
                      {event.task_id ? `Task ${event.task_id}: ` : "Parallel worker: "}{event.worker.replaceAll('_', ' ')}
                      {event.dependencies?.length ? ` · depends on ${event.dependencies.join(", ")}` : ""}
                      {event.duration_ms != null ? ` · ${event.duration_ms} ms` : ''}
                    </small>
                  )}
                </div>
              </li>
            ))}
          </ol>
          {run.task_results?.length > 0 && (
            <div className="inspector-evidence">
              <h3>Dynamic task plan</h3>
              {run.task_results.map(task => (
                <details className="json-details" key={task.task_id}>
                  <summary>{task.task_id} · {task.kind} · {task.status}</summary>
                  <p>{task.summary}</p>
                  {task.retrieval_mode && <p>Retrieval: {task.retrieval_mode}</p>}
                  {Object.entries(task.providers || {}).map(([key, value]) => <p key={key}>{key}: {value}</p>)}
                  <RetrievalDetails diagnostics={task.retrieval_diagnostics} />
                  {task.policy_sections?.map(section => <p key={section.id}>{section.filename} · v{section.version}</p>)}
                </details>
              ))}
            </div>
          )}
          {run.order_selection && (
            <div className="inspector-evidence">
              <h3>Order discovery</h3>
              <Stat label="Matching items" value={run.order_selection.candidates.length} />
              <Stat label="Next action" value="Customer selects purchase" />
            </div>
          )}
          {run.ticket_preview && (
            <div className="inspector-evidence">
              <h3>Pending ticket draft</h3>
              <Stat label="Draft ID" value={run.ticket_preview.draft_id.slice(0, 8)} />
              <Stat label="Category" value={run.ticket_preview.category.replaceAll("_", " ")} />
              <Stat label="Subject" value={run.ticket_preview.subject} />
            </div>
          )}
          {run.created_ticket && (
            <div className="inspector-evidence">
              <h3>Confirmed demo ticket</h3>
              <Stat label="Ticket ID" value={run.created_ticket.ticket_id} />
              <Stat label="Status" value={run.created_ticket.status} />
            </div>
          )}
          {run.evidence && (
            <div className="inspector-evidence">
              <h3>Verified evidence</h3>
              <Stat label="Source" value={run.evidence.source || 'Not verified'} />
              <Stat label="Delay reason" value={run.evidence.delay_reason || 'Not verified'} />
              <Stat label="Reason code" value={run.evidence.reason_code || 'None'} />
            </div>
          )}
          {run.policy_evidence && (
            <div className="inspector-evidence">
              <h3>Support policy evidence</h3>
              <Stat label="Status" value={run.policy_evidence.status.replaceAll('_', ' ')} />
              <Stat label="Source" value={run.policy_evidence.source || 'Not verified'} />
              <Stat label="Retrieval mode" value={run.policy_evidence.retrieval_mode || 'json'} />
              {run.policy_evidence.retrieval_mode === 'rag' ? (
                <>
                  <Stat label="Embedding model" value={run.policy_evidence.embedding_model} />
                  <Stat label="Reason code" value={run.policy_evidence.reason_code || 'None'} />
                  {(run.policy_evidence.retrieved_chunks || []).map(chunk => (
                    <details className="json-details" key={chunk.id}>
                      <summary>{chunk.policy_id} · {chunk.title} {typeof chunk.similarity === "number" ? ` · ${chunk.similarity.toFixed(3)}` : ""}</summary>
                      <p>{chunk.filename} · v{chunk.version}</p>
                      <p>{chunk.content}</p>
                    </details>
                  ))}
                </>
              ) : (
                <Stat label="Waiting period" value={run.policy_evidence.escalation_after_days ? `${run.policy_evidence.escalation_after_days} days` : 'Not verified'} />
              )}
              <RetrievalDetails diagnostics={run.policy_evidence.retrieval_diagnostics} />
              <Stat label="Guidance items" value={run.policy_evidence.guidance?.length || 0} />
            </div>
          )}
          {run.review_required && (
            <p className="inspector-warning">Review required is a status flag only. No ticket or human approval workflow has been created.</p>
          )}
          <details className="json-details">
            <summary>View structured response</summary>
            <pre>{JSON.stringify(run, null, 2)}</pre>
          </details>
        </div>
      )}
    </aside>
  )
}
