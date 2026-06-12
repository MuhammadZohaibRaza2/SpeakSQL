import { useState, useRef, useEffect } from 'react'

/**
 * Simple SQL syntax highlighter — converts SQL text to spans with class names.
 */
function highlightSQL(sql) {
  if (!sql) return ''
  const keywords = /\b(SELECT|FROM|WHERE|JOIN|LEFT|RIGHT|INNER|OUTER|ON|AND|OR|NOT|IN|AS|ORDER|BY|GROUP|HAVING|LIMIT|OFFSET|INSERT|INTO|VALUES|UPDATE|SET|DELETE|DROP|CREATE|TABLE|ALTER|ADD|COLUMN|INDEX|PRIMARY|KEY|FOREIGN|REFERENCES|DISTINCT|COUNT|SUM|AVG|MAX|MIN|BETWEEN|LIKE|IS|NULL|EXISTS|UNION|ALL|CASE|WHEN|THEN|ELSE|END|ASC|DESC|TRUNCATE|CASCADE|WITH|RECURSIVE)\b/gi
  const strings = /('([^'\\]|\\.)*')/g
  const numbers = /\b(\d+(\.\d+)?)\b/g
  const comments = /(--.*$)/gm
  const funcs = /\b(COUNT|SUM|AVG|MAX|MIN|COALESCE|IFNULL|CAST|CONVERT|CONCAT|SUBSTRING|TRIM|UPPER|LOWER|NOW|CURRENT_TIMESTAMP)\b/gi

  let result = sql
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')

  result = result.replace(comments, '<span class="comment">$1</span>')
  result = result.replace(strings, '<span class="string">$1</span>')
  result = result.replace(funcs, '<span class="function">$1</span>')
  result = result.replace(keywords, '<span class="keyword">$1</span>')
  result = result.replace(numbers, '<span class="number">$1</span>')

  return result
}

/**
 * Render markdown-like bold text.
 */
function renderText(text) {
  if (!text) return null
  // Simple bold: **text** → <strong>text</strong>
  const parts = text.split(/(\*\*[^*]+\*\*)/g)
  return parts.map((part, i) => {
    if (part.startsWith('**') && part.endsWith('**')) {
      return <strong key={i}>{part.slice(2, -2)}</strong>
    }
    return <span key={i}>{part}</span>
  })
}

export default function ChatView({ messages, onSend, isLoading, isAnonymous }) {
  const [input, setInput] = useState('')
  const [schemaInput, setSchemaInput] = useState('')
  const [showSchemaBox, setShowSchemaBox] = useState(false)
  const messagesEndRef = useRef(null)
  const textareaRef = useRef(null)

  // Auto-scroll to bottom
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, isLoading])

  // Auto-resize textarea
  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto'
      textareaRef.current.style.height = Math.min(textareaRef.current.scrollHeight, 140) + 'px'
    }
  }, [input])

  const handleSubmit = (e) => {
    e.preventDefault()
    if (!input.trim() || isLoading) return

    if (isAnonymous && schemaInput.trim()) {
      onSend(input.trim(), schemaInput.trim())
    } else {
      onSend(input.trim())
    }
    setInput('')
  }

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSubmit(e)
    }
  }

  const copyToClipboard = (text) => {
    navigator.clipboard.writeText(text)
  }

  return (
    <div className="chat-view">
      {/* Messages */}
      <div className="chat-messages">
        {messages.map((msg, idx) => (
          <div
            key={idx}
            className={`chat-message chat-message-${msg.role}`}
            style={{ animationDelay: `${Math.min(idx * 50, 300)}ms` }}
          >
            <div className="msg-header">
              <div className={`msg-avatar ${msg.role === 'user' ? 'msg-avatar-user' : 'msg-avatar-assistant'}`}>
                {msg.role === 'user' ? '👤' : '⚡'}
              </div>
              <span className="msg-sender">{msg.role === 'user' ? 'You' : 'SpeakSQL'}</span>
              {msg.timestamp && (
                <span className="msg-time">
                  {new Date(msg.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                </span>
              )}
              {msg.is_dangerous && (
                <span className="badge badge-danger">⚠ Dangerous</span>
              )}
            </div>

            <div className="msg-body">
              {/* Text content */}
              {msg.content && (
                <div className="msg-text">{renderText(msg.content)}</div>
              )}

              {/* SQL Block */}
              {msg.sql && (
                <div className="msg-sql-block">
                  <div className="code-block">
                    <div className="code-block-header">
                      <span>SQL</span>
                      <button
                        className="btn btn-ghost btn-sm"
                        onClick={() => copyToClipboard(msg.sql)}
                        title="Copy SQL"
                      >
                        📋 Copy
                      </button>
                    </div>
                    <pre dangerouslySetInnerHTML={{ __html: highlightSQL(msg.sql) }} />
                  </div>
                </div>
              )}

              {/* Query Results */}
              {msg.results && (
                <div className="msg-results-block">
                  {msg.results.error ? (
                    <div className="msg-error">❌ {msg.results.error}</div>
                  ) : msg.results.rows && msg.results.rows.length > 0 ? (
                    <>
                      <div className="msg-results-header">
                        <span>📊 Results ({msg.results.row_count} rows)</span>
                      </div>
                      <div className="data-table-wrapper">
                        <table className="data-table">
                          <thead>
                            <tr>
                              {msg.results.columns.map((col, ci) => (
                                <th key={ci}>{col}</th>
                              ))}
                            </tr>
                          </thead>
                          <tbody>
                            {msg.results.rows.map((row, ri) => (
                              <tr key={ri}>
                                {msg.results.columns.map((col, ci) => (
                                  <td key={ci}>{row[col] !== null && row[col] !== undefined ? String(row[col]) : '—'}</td>
                                ))}
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </>
                  ) : msg.results.message ? (
                    <div className="msg-affected">✅ {msg.results.message}</div>
                  ) : msg.results.row_count === 0 && !msg.results.message ? (
                    <div className="msg-affected">ℹ️ Query returned no results.</div>
                  ) : null}
                </div>
              )}
            </div>
          </div>
        ))}

        {/* Typing indicator */}
        {isLoading && (
          <div className="chat-typing">
            <div className="typing-bubble">
              <div className="msg-avatar msg-avatar-assistant" style={{ width: 24, height: 24, fontSize: '0.75rem' }}>⚡</div>
              <div className="typing-dots">
                <span></span>
                <span></span>
                <span></span>
              </div>
              <span className="typing-label">Generating SQL...</span>
            </div>
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      {/* Input Area */}
      <div className="chat-input-area">
        {/* Anonymous mode: schema input toggle */}
        {isAnonymous && (
          <div style={{ marginBottom: 10 }}>
            <button
              className="btn btn-ghost btn-sm"
              onClick={() => setShowSchemaBox(s => !s)}
              style={{ marginBottom: 8 }}
            >
              {showSchemaBox ? '▼ Hide Schema Input' : '▶ Paste Schema (CREATE TABLE statements)'}
            </button>
            {showSchemaBox && (
              <textarea
                className="chat-input-field"
                style={{ minHeight: 80, marginBottom: 8, fontFamily: 'var(--font-mono)', fontSize: '0.8125rem' }}
                placeholder={'Paste your CREATE TABLE statements here...\n\nCREATE TABLE employees (\n  id INTEGER PRIMARY KEY,\n  name TEXT,\n  department TEXT\n);'}
                value={schemaInput}
                onChange={(e) => setSchemaInput(e.target.value)}
                spellCheck={false}
              />
            )}
          </div>
        )}

        <form className="chat-input-wrapper" onSubmit={handleSubmit}>
          <textarea
            ref={textareaRef}
            className="chat-input-field"
            placeholder={isAnonymous
              ? 'Ask a question about your schema...'
              : 'Ask about your data in plain English... (Shift+Enter for new line)'}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            rows={1}
            spellCheck={false}
          />
          <button
            type="submit"
            className="chat-send-btn"
            disabled={!input.trim() || isLoading}
            title="Send message"
          >
            ↑
          </button>
        </form>

        {isAnonymous && !showSchemaBox && (
          <p className="anon-hint">
            💡 Tip: Click "Paste Schema" above to provide your database structure, then ask questions about it.
          </p>
        )}
      </div>
    </div>
  )
}
