import { getChatStatusInfo } from '../../chatUtils'

export function ChatMessage({ message, onInspect }) {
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
        {message.run && (
          <button type="button" className="trace-link" onClick={() => onInspect(message.run)}>
            ◈ Inspect this run
          </button>
        )}
      </div>
    </article>
  )
}
