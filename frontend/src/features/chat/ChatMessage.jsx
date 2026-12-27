import { getChatStatusInfo } from '../../chatUtils'

export function ChatMessage({ message, onInspect, canAct, canSelect, canResume, onResume, onSelect, onConfirm, onCancel }) {
  const isAssistant = message.role === 'assistant'
  const status = message.run ? getChatStatusInfo(message.run.status) : null

  return (
    <article className={'chat-message ' + (isAssistant ? 'assistant-message' : 'user-message')}>
      <div className={'message-avatar ' + (isAssistant ? 'assistant-avatar' : 'user-avatar')} aria-hidden="true">
        {isAssistant ? 'A' : 'U'}
      </div>
      <div className="message-content">
        <div className="message-header">
          <strong>{isAssistant ? 'AgentDesk AI' : 'You'}</strong>
          {status && <span className={'message-status ' + status.tone}>{status.label}</span>}
          {message.error && <span className="message-status warning">Request failed</span>}
        </div>
        <p>{message.content}</p>
        {!message.run?.review_required && message.run?.policy_evidence?.retrieved_chunks?.length > 0 && (
          <details className="json-details">
            <summary>Retrieved policy references</summary>
            {message.run.policy_evidence.retrieved_chunks.map(chunk => (
              <p key={chunk.id}>{chunk.policy_id} · {chunk.title} · v{chunk.version}</p>
            ))}
          </details>
        )}
        {message.run?.order_selection && (
          <div className="ticket-preview" aria-label="Select purchased item">
            <span className="ticket-preview-heading">Choose the affected purchase</span>
            {message.run.order_selection.candidates.map(item => (
              <button key={item.item_id} className="order-option" type="button" disabled={!canSelect}
                onClick={() => onSelect(message.run.order_selection, item)}>
                <strong>{item.product_name}</strong>
                <span>{item.order_id} · {item.purchase_date} · {item.order_status}</span>
                <span>Select purchase →</span>
              </button>
            ))}
            <p className="ticket-preview-note">Only demo customer purchases are listed. No ticket exists yet.</p>
          </div>
        )}
        {message.run?.pending_selections?.map(task => (
          <div key={task.task_id} className="ticket-preview" aria-label="Select purchased item">
            <span className="ticket-preview-heading">{task.target}</span>
            {task.candidates.map(item => (
              <button key={item.item_id} type="button" className="order-option" disabled={!canResume}
                onClick={() => onResume(message.run.orchestration_token, task, item)}>
                <strong>{item.product_name}</strong>
                <span>{item.order_id} · {item.purchase_date} · {item.order_status}</span>
                <span>Select purchase →</span>
              </button>
            ))}
          </div>
        ))}
        {message.run?.task_results?.filter(task => task.kind === 'policy' && task.policy_sections.length > 0).map(task => (
          <details className="json-details" key={task.task_id}>
            <summary>Policy references · {task.task_id}</summary>
            {task.policy_sections.map(section => <p key={section.id}>{section.policy_id} · {section.title} · v{section.version}</p>)}
          </details>
        ))}
        {[message.run?.ticket_preview, ...(message.run?.ticket_previews || [])].filter(Boolean).map(draft => (
          <div key={draft.draft_id} className="ticket-preview" aria-label="Support ticket draft">
            <span className="ticket-preview-heading">Draft — confirmation required</span>
            <div><span>Order</span><strong>{draft.order_id ?? "Not applicable"}</strong></div>
            {draft.product_name && <div><span>Product</span><strong>{draft.product_name}</strong></div>}
            <div><span>Category</span><strong>{draft.category.replaceAll("_", " ")}</strong></div>
            <div><span>Subject</span><strong>{draft.subject}</strong></div>
            <div><span>Your original message</span><strong>{draft.customer_message}</strong></div>
            <p className="ticket-preview-note">No ticket exists until you confirm. Only synthetic data is used.</p>
            <div className="ticket-preview-actions">
              <button type="button" className="submit-button" onClick={() => onConfirm(draft)} disabled={!canAct(draft)}>Confirm &amp; create</button>
              <button type="button" className="cancel-button" onClick={() => onCancel(draft)} disabled={!canAct(draft)}>Cancel draft</button>
            </div>
          </div>
        ))}
        {message.run?.created_ticket && (
          <div className="ticket-created" aria-label="Created support ticket">
            <strong>Demo ticket created: {message.run.created_ticket.ticket_id}</strong>
            <span>{message.run.created_ticket.order_id ? "Order " + message.run.created_ticket.order_id : "General support"} · Status: {message.run.created_ticket.status}</span>
          </div>
        )}
        {message.run && (
          <button type="button" className="trace-link" onClick={() => onInspect(message.run)}>
            ◈ Inspect this run
          </button>
        )}
      </div>
    </article>
  )
}
