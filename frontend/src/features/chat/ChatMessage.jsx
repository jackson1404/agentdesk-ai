import { getChatStatusInfo } from '../../chatUtils'

export function ChatMessage({ message, onInspect, canAct, onConfirm, onCancel }) {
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
        {message.run?.ticket_preview && (
          <div className="ticket-preview" aria-label="Support ticket draft">
            <span className="ticket-preview-heading">Draft — confirmation required</span>
            <div><span>Order</span><strong>{message.run.ticket_preview.order_id}</strong></div>
            <div><span>Category</span><strong>{message.run.ticket_preview.category.replaceAll("_", " ")}</strong></div>
            <div><span>Subject</span><strong>{message.run.ticket_preview.subject}</strong></div>
            <div><span>Your original message</span><strong>{message.run.ticket_preview.customer_message}</strong></div>
            <p className="ticket-preview-note">No ticket exists until you confirm. Only synthetic data is used.</p>
            <div className="ticket-preview-actions">
              <button type="button" className="submit-button" onClick={() => onConfirm(message.run.ticket_preview)} disabled={!canAct}>Confirm &amp; create</button>
              <button type="button" className="cancel-button" onClick={() => onCancel(message.run.ticket_preview)} disabled={!canAct}>Cancel draft</button>
            </div>
          </div>
        )}
        {message.run?.created_ticket && (
          <div className="ticket-created" aria-label="Created support ticket">
            <strong>Demo ticket created: {message.run.created_ticket.ticket_id}</strong>
            <span>Order {message.run.created_ticket.order_id} · Status: {message.run.created_ticket.status}</span>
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
