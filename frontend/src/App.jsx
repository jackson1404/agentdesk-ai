import { useEffect, useState } from 'react'
import { fetchHealth, fetchOrders, investigateShipment } from './api'
import { buildInquiry, describeTool, getStatusInfo } from './utils'

const QUICK_PROMPTS = [
  'Why has my order not arrived?',
  'Please investigate my shipment delay.',
  'Can you verify what is causing the delay?',
]

function BrandMark() {
  return <div className="brand-mark" aria-hidden="true"><span>A</span><span className="brand-dot" /></div>
}

function ToolTrace({ evidence }) {
  return (
    <section className="trace-card" aria-label="Investigation evidence">
      <div className="card-heading">
        <div>
          <span className="eyebrow">Execution observability</span>
          <h3>Tool execution trace</h3>
        </div>
        <span className="trace-count">{evidence.tool_trace.length} events</span>
      </div>
      <div className="trace-line">
        {evidence.tool_trace.length > 0 ? evidence.tool_trace.map((tool, index) => (
          <div className="trace-step" key={index}>
            <span className={'trace-index' + (tool === 'lookup_timeout' ? ' trace-error' : '')}>
              {tool === 'lookup_timeout' ? '!' : index + 1}
            </span>
            <span>{describeTool(tool)}</span>
          </div>
        )) : <p>No tools were called.</p>}
      </div>
      <div className="evidence-grid">
        <div><span>Source</span><strong>{evidence.source ?? 'Not verified'}</strong></div>
        <div><span>Review</span><strong>{evidence.review_required ? 'Required' : 'Not required'}</strong></div>
        <div><span>Reason code</span><strong>{evidence.reason_code ?? 'None'}</strong></div>
      </div>
      {evidence.delay_reason && <div className="evidence-reason"><span>Verified delay reason</span><strong>{evidence.delay_reason}</strong></div>}
      <details className="json-details">
        <summary>View raw structured evidence</summary>
        <pre>{JSON.stringify(evidence, null, 2)}</pre>
      </details>
    </section>
  )
}

export default function App() {
  const [orders, setOrders] = useState([])
  const [orderId, setOrderId] = useState('')
  const [question, setQuestion] = useState(QUICK_PROMPTS[0])
  const [health, setHealth] = useState(null)
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    let active = true
    Promise.all([fetchOrders(), fetchHealth()])
      .then(([items, status]) => {
        if (!active) return
        setOrders(items)
        setOrderId(items[0]?.order_id ?? '')
        setHealth(status)
      })
      .catch((failure) => {
        if (active) setError('Cannot connect to FastAPI. Start the Python backend on port 8000. ' + failure.message)
      })
    return () => { active = false }
  }, [])

  async function submit(event) {
    event.preventDefault()
    if (!orderId || !question.trim() || loading) return
    setError('')
    setResult(null)
    setLoading(true)
    try {
      setResult(await investigateShipment(buildInquiry(orderId, question)))
    } catch (failure) {
      setError(failure.message)
    } finally {
      setLoading(false)
    }
  }

  const statusInfo = result ? getStatusInfo(result.status) : null

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand"><BrandMark /><div><strong>AgentDesk <span>AI</span></strong><small>Support intelligence</small></div></div>
        <p className="sidebar-label">WORKSPACE</p>
        <div className="nav-active"><span className="nav-symbol">◈</span> Shipment investigation</div>
        <p className="sidebar-label section-space">COMING NEXT</p>
        <div className="nav-muted"><span className="nav-symbol">◎</span> Intent routing <span className="soon">Soon</span></div>
        <div className="nav-muted"><span className="nav-symbol">▤</span> Ticket processing <span className="soon">Soon</span></div>
        <div className="nav-muted"><span className="nav-symbol">◫</span> Return assessment <span className="soon">Soon</span></div>
        <div className="sidebar-bottom">
          <div className="side-note"><strong>Milestone 1</strong><span>Deterministic investigation with model-backed response drafting.</span></div>
          <a href="https://github.com/jackson1404/agentdesk-ai" target="_blank" rel="noreferrer">View source on GitHub ↗</a>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div className="breadcrumb">Workspace <span>/</span> Shipment investigation</div>
          <div className="topbar-right">
            <span className={'connection' + (health ? ' connected' : '')}>{health ? '● API connected' : '○ API offline'}</span>
            <span className="environment-label">{health?.inference_mode ?? 'unknown'} mode</span>
          </div>
        </header>

        <div className="content">
          <div className="hero-top"><span className="pill">LIVE WORKFLOW LAB</span><span className="hero-version">MILESTONE 01 / 07</span></div>
          <h1>Shipment <em>investigation.</em></h1>
          <p className="hero-description">A transparent customer-support workflow that checks real structured evidence from synthetic business tools before preparing a response.</p>

          <div className="metrics" aria-label="Demo capabilities">
            <div><span className="metric-icon blue">◇</span><strong>3</strong><small>Available business tools</small></div>
            <div><span className="metric-icon teal">✓</span><strong>Read-only</strong><small>Safe investigation</small></div>
            <div><span className="metric-icon purple">⌁</span><strong>Auditable</strong><small>Every tool call traced</small></div>
          </div>

          <section className="workspace-card">
            <div className="card-heading">
              <div><span className="eyebrow">Start investigation</span><h2>Ask about a shipment</h2></div>
              <span className="tag">Synthetic data</span>
            </div>
            <form onSubmit={submit}>
              <label htmlFor="order-id">Order reference</label>
              <select id="order-id" value={orderId} onChange={(e) => { setOrderId(e.target.value); setResult(null) }} disabled={loading || orders.length === 0}>
                {orders.length === 0 && <option value="">Waiting for API...</option>}
                {orders.map((item) => <option value={item.order_id} key={item.order_id}>{item.order_id} — {item.status}</option>)}
              </select>
              <label htmlFor="question">Customer message</label>
              <textarea id="question" rows="3" maxLength="1000" value={question} onChange={(e) => setQuestion(e.target.value)} disabled={loading} placeholder="Describe the customer's shipment issue..." />
              <div className="quick-label">Try an example</div>
              <div className="quick-prompts">
                {QUICK_PROMPTS.map((prompt) => (
                  <button type="button" key={prompt} className="prompt-chip" onClick={() => setQuestion(prompt)} disabled={loading}>{prompt}</button>
                ))}
              </div>
              <div className="form-footer">
                <span><span className="green-dot">●</span> Read-only · No customer records modified</span>
                <button className="submit-button" type="submit" disabled={loading || !orderId || !question.trim()}>
                  {loading ? 'Investigating…' : 'Run investigation →'}
                </button>
              </div>
            </form>
          </section>

          {error && <div className="error-banner" role="alert"><strong>Request failed</strong><p>{error}</p></div>}

          {result && (
            <div className="result-stack" aria-live="polite">
              <section className="response-card">
                <div className="card-heading">
                  <div><span className="eyebrow">Investigation result</span><h2>Support response</h2></div>
                  <span className={'status-badge ' + statusInfo.tone}>{statusInfo.label}</span>
                </div>
                <p className="answer-text">{result.answer}</p>
                <div className="response-footer">
                  <span>Model route: <strong>{result.model_route ?? 'Not called'}</strong></span>
                  <span>{result.is_ai_draft ? 'AI draft — not an approved business action' : 'Deterministic demo response'}</span>
                </div>
              </section>
              <ToolTrace evidence={result.evidence} />
            </div>
          )}
          <footer className="footer">Portfolio prototype · Synthetic records only · No refunds or order updates · Built with React and FastAPI</footer>
        </div>
      </main>
    </div>
  )
}
