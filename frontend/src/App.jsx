import { useEffect, useRef, useState } from 'react'
import { fetchHealth, sendChat } from './api'
import { ChatMessage } from './features/chat/ChatMessage'
import { RunInspector } from './features/execution/RunInspector'
import { applyTheme, getInitialTheme, nextTheme } from './theme'

const PROMPTS = [
  { icon: '📦', title: 'Track an order', text: 'Why is my order ORD-1001 delayed?' },
  { icon: '🔎', title: 'Multiple orders and policy', text: 'Where are my headphones and mouse? What is your refund policy?' },
  { icon: '🎫', title: 'Support request', text: 'My Sony headphones are broken. Please create a support ticket.' },
  { icon: '↩', title: 'Return request', text: 'Can I return my order ORD-1003?' },
]

const WELCOME = {
  id: 'welcome',
  role: 'assistant',
  content: "Welcome to AgentDesk AI. I can investigate synthetic shipments and prepare support-ticket drafts for your confirmation. Ask using an order ID, product name, purchase date, or policy question.",
}

function Brand() {
  return (
    <div className="brand">
      <div className="brand-mark" aria-hidden="true">A<span className="brand-dot" /></div>
      <div><strong>AgentDesk <span>AI</span></strong><small>Agentic support workspace</small></div>
    </div>
  )
}

export default function App() {
  const [theme, setTheme] = useState(getInitialTheme)
  const [health, setHealth] = useState(null)
  const [messages, setMessages] = useState([WELCOME])
  const [text, setText] = useState('')
  const [activeRun, setActiveRun] = useState(null)
  const [inspectorOpen, setInspectorOpen] = useState(() => typeof window !== 'undefined' && window.innerWidth > 760)
  const [contextOrderId, setContextOrderId] = useState(null)
  const [pendingSelection, setPendingSelection] = useState(null)
  const [pendingTickets, setPendingTickets] = useState([])
  const [resolvedDrafts, setResolvedDrafts] = useState([])
  const [pendingRuns, setPendingRuns] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const bottomRef = useRef(null)

  useEffect(() => {
    applyTheme(theme)
  }, [theme])

  useEffect(() => {
    let mounted = true
    fetchHealth().then(status => {
      if (mounted) setHealth(status)
    }).catch(() => {
      if (mounted) setHealth(null)
    })
    return () => { mounted = false }
  }, [])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [messages, loading])

  function newChat() {
    if (loading) return
    setMessages([WELCOME])
    setContextOrderId(null)
    setPendingTickets([])
    setResolvedDrafts([])
    setPendingRuns([])
    setPendingSelection(null)
    setActiveRun(null)
    setError('')
    setText('')
  }

  async function send(event, suppliedMessage, ticketAction = null, ticketDraftId = null, selection = null, orchestration = null) {
    event?.preventDefault()
    const message = (suppliedMessage ?? text).trim()
    if (!message || loading) return
    if (!selection && !orchestration && !ticketAction && pendingRuns.length === 1) {
      const current = [...messages].reverse().find(m => m.run?.orchestration_token === pendingRuns[0])
      const phrase = message.toLowerCase().replace(/^(the|select|choose)\s+/, '').replace(/[.!?]$/, '')
      const candidates = current?.run?.pending_selections?.flatMap(task => task.candidates) || []
      if (/^(first|second|third)( one)?$|^one (bought|from) (yesterday|today)$/.test(phrase) ||
          candidates.some(item => item.order_id.toLowerCase() === phrase || item.item_id.toLowerCase() === phrase ||
            (phrase.length >= 3 && item.product_name.toLowerCase().includes(phrase)))) {
        orchestration = {token: pendingRuns[0]}
      }
    }
    const draftId = ticketDraftId ?? (pendingTickets.length === 1 ? pendingTickets[0].draft_id : null)
    const normalized = message.toLowerCase().replace(/[!.,]/g, '').trim()
    const explicitAction = (selection || orchestration) ? null : ticketAction || (draftId && /^(yes|yes submit|yes submit it|yes please submit|submit it|confirm|confirm ticket)$/.test(normalized) ? 'confirm' : null) || (draftId && /^(cancel|cancel ticket|no cancel)$/.test(normalized) ? 'cancel' : null)

    setMessages(previous => [
      ...previous,
      { id: 'user-' + Date.now(), role: 'user', content: message },
    ])
    setText('')
    setError('')
    setLoading(true)

    try {
      const data = await sendChat(message, contextOrderId, explicitAction, explicitAction ? draftId : null, selection, orchestration)
      setMessages(previous => [
        ...previous,
        { id: data.request_id, role: 'assistant', content: data.answer, run: data },
      ])
      if (data.order_id) setContextOrderId(data.order_id)
      else if (data.intent === 'orchestration') setContextOrderId(null)
      if (data.order_selection || selection) setPendingSelection(data.order_selection ?? null)
      const finished = explicitAction && ['ticket_created', 'ticket_cancelled'].includes(data.status) ? draftId : null
      if (finished) setResolvedDrafts(previous => [...previous, finished])
      const incoming = [data.ticket_preview, ...(data.ticket_previews || [])].filter(Boolean)
      setPendingTickets(previous => {
        const drafts = new Map([...previous, ...incoming].map(draft => [draft.draft_id, draft]))
        return [...drafts.values()].filter(draft => draft.draft_id !== finished && !resolvedDrafts.includes(draft.draft_id))
      })
      setPendingRuns(previous => [...previous.filter(token => !data.task_plan || token !== orchestration?.token),
        ...(data.orchestration_token ? [data.orchestration_token] : [])])
      setActiveRun(data)
      // Mobile does not force-open an overlay after each message.
    } catch (failure) {
      setError(failure.message)
      setMessages(previous => [
        ...previous,
        { id: 'error-' + Date.now(), role: 'assistant', content: 'The request could not be completed. Please check the API connection and try again.', error: true },
      ])
    } finally {
      setLoading(false)
    }
  }

  function handleComposerKeys(event) {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      send(event)
    }
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <Brand />
        <div className="sidebar-actions">
          <button className="new-chat-button" onClick={newChat} disabled={loading}>+ New conversation</button>
        </div>
        <p className="sidebar-label">WORKSPACE</p>
        <div className="nav-active">◈ <span>AI Chat</span></div>
        <div className="sidebar-info">
          <div className="side-icon">◇</div>
          <strong>One chat. Multiple workflows.</strong>
          <p>Intent routing selects the available business workflow. The inspector shows what actually ran.</p>
        </div>
        <div className="sidebar-bottom">
          <div className="side-note"><strong>Demo environment</strong><span>Synthetic orders and tickets · No real customer records</span></div>
          <a href="https://github.com/jackson1404/agentdesk-ai" target="_blank" rel="noreferrer">View source on GitHub ↗</a>
        </div>
      </aside>

      <div className="workspace">
        <header className="topbar">
          <div className="breadcrumb">Workspace <span>/</span> AI Chat</div>
          <div className="topbar-right">
            <button className="mobile-new-chat" onClick={newChat} disabled={loading} aria-label="New conversation">+ New</button>
            <span className={'connection' + (health ? ' connected' : '')}>{health ? '● API connected' : '○ API offline'}</span>
            <span className="environment-label">{health?.inference_mode ?? 'unknown'} inference</span>
            <button
              className="theme-toggle"
              type="button"
              onClick={() => setTheme(current => nextTheme(current))}
              aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} mode`}
              title={`Switch to ${theme === 'dark' ? 'light' : 'dark'} mode`}
            >
              <span aria-hidden="true">{theme === 'dark' ? '☀' : '☾'}</span>
              <span className="theme-toggle-label">{theme === 'dark' ? 'Light' : 'Dark'}</span>
            </button>
            <button className="inspector-toggle" onClick={() => setInspectorOpen(v => !v)} aria-expanded={inspectorOpen} aria-controls="run-inspector">
              {inspectorOpen ? 'Hide trace' : 'Show trace'}
            </button>
          </div>
        </header>

        <div className={'chat-layout' + (inspectorOpen ? '' : ' inspector-hidden')}>
          <main className="chat-main">
            <div className="chat-heading">
              <div>
                <span className="eyebrow">UNIFIED WORKFLOW · MILESTONES 01–04</span>
                <h1>How can I <em>help?</em></h1>
                <p>Ask about multiple orders, policies or support issues in one message.</p>
              </div>
              <span className="demo-tag">Synthetic data</span>
            </div>

            <section className="messages" aria-label="Conversation" aria-live="polite">
              {messages.map(message => (
                <ChatMessage
                  key={message.id}
                  message={message}
                  onInspect={run => { setActiveRun(run); setInspectorOpen(true) }}
                  canAct={draft => pendingTickets.some(item => item.draft_id === draft.draft_id) && !loading}
                  canResume={Boolean(message.run?.orchestration_token && pendingRuns.includes(message.run.orchestration_token) && !loading)}
                  onResume={(token, task, item) => send(null, "Select " + item.product_name + " (" + item.order_id + ")", null, null, null,
                    {token, task_id: task.task_id, item_id: item.item_id})}
                  canSelect={Boolean(message.run?.order_selection && pendingSelection?.selection_id === message.run.order_selection.selection_id && !loading)}
                  onSelect={(selection, item) => send(null, "Select " + item.product_name + " (" + item.order_id + ")", null, null, {selection_id: selection.selection_id, item_id: item.item_id})}
                  onConfirm={draft => send(null, "Confirm ticket", "confirm", draft.draft_id)}
                  onCancel={draft => send(null, "Cancel ticket", "cancel", draft.draft_id)}
                />
              ))}
              {messages.length === 1 && (
                <div className="suggestions" aria-label="Suggested prompts">
                  {PROMPTS.map(prompt => (
                    <button key={prompt.title} type="button" className="suggestion" onClick={() => send(null, prompt.text)} disabled={loading}>
                      <span className="suggestion-icon">{prompt.icon}</span>
                      <strong>{prompt.title}</strong>
                      <small>{prompt.text}</small>
                    </button>
                  ))}
                </div>
              )}
              {loading && <div className="typing-indicator" role="status">◌ Classifying and processing request…</div>}
              <div ref={bottomRef} />
            </section>

            <div className="composer-wrap">
              {error && <p className="chat-error" role="alert">{error}</p>}
              <form className="composer" onSubmit={event => send(event)}>
                <label className="sr-only" htmlFor="chat-message">Chat message</label>
                <textarea
                  id="chat-message"
                  value={text}
                  onChange={event => setText(event.target.value)}
                  onKeyDown={handleComposerKeys}
                  placeholder="Ask about an order, a return, or a support ticket..."
                  disabled={loading}
                  maxLength={1000}
                  rows={2}
                />
                <button className="send-button" type="submit" disabled={!text.trim() || loading} aria-label="Send message">
                  {loading ? '…' : '↑'}
                </button>
              </form>
              <div className="composer-note">Enter to send · Shift+Enter for a new line · Demo only · Chat history is not saved</div>
            </div>
          </main>

          {inspectorOpen && <RunInspector run={activeRun} onClose={() => setInspectorOpen(false)} />}
        </div>
      </div>
    </div>
  )
}
