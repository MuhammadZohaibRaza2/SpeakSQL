import { useState, useEffect } from 'react'
import ConnectionPanel from './components/ConnectionPanel'
import ChatView from './components/ChatView'
import SchemaPanel from './components/SchemaPanel'
import ConfirmModal from './components/ConfirmModal'
import './App.css'

function App() {
  const [sessionId, setSessionId] = useState(null)
  const [dbType, setDbType] = useState(null)
  const [dbName, setDbName] = useState(null)
  const [schema, setSchema] = useState({})
  const [messages, setMessages] = useState([])
  const [isLoading, setIsLoading] = useState(false)
  const [showSchema, setShowSchema] = useState(true)
  const [modelMode, setModelMode] = useState('unknown')
  const [pendingDanger, setPendingDanger] = useState(null)

  // Check API status on load, poll while model is loading
  useEffect(() => {
    const checkStatus = () => {
      fetch('/api/status')
        .then(r => r.json())
        .then(data => setModelMode(data.model_mode))
        .catch(() => setModelMode('offline'))
    }
    checkStatus()
    const interval = setInterval(() => {
      if (modelMode === 'loading' || modelMode === 'unknown') {
        checkStatus()
      }
    }, 5000)
    return () => clearInterval(interval)
  }, [modelMode])

  const handleConnect = async (connectionData) => {
    setIsLoading(true)
    try {
      let response
      if (connectionData.anonymous) {
        response = await fetch('/api/connect/anonymous', { method: 'POST' })
      } else {
        response = await fetch('/api/connect', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            db_type: connectionData.dbType,
            connection_string: connectionData.connectionString,
          }),
        })
      }

      const data = await response.json()

      if (!response.ok) {
        throw new Error(data.detail || 'Connection failed')
      }

      setSessionId(data.session_id)
      setDbType(data.db_type)
      setDbName(data.db_name)
      setSchema(data.schema)
      setMessages([
        {
          role: 'assistant',
          content: connectionData.anonymous
            ? '👋 Welcome to **Anonymous Mode**! Paste your database schema in the chat and I\'ll generate SQL queries for you.'
            : `✅ Connected to **${data.db_name}** (${data.db_type}). I found **${data.table_count} tables**. Ask me anything about your data!`,
          timestamp: new Date().toISOString(),
        },
      ])
    } catch (err) {
      alert(err.message)
    } finally {
      setIsLoading(false)
    }
  }

  const handleDisconnect = async () => {
    if (sessionId) {
      try {
        await fetch('/api/disconnect', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ session_id: sessionId }),
        })
      } catch {}
    }
    setSessionId(null)
    setDbType(null)
    setDbName(null)
    setSchema({})
    setMessages([])
  }

  const handleSendMessage = async (message, schemaOverride = null) => {
    // Add user message immediately
    const userMsg = { role: 'user', content: message, timestamp: new Date().toISOString() }
    setMessages(prev => [...prev, userMsg])
    setIsLoading(true)

    try {
      const response = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          session_id: sessionId,
          message,
          schema_override: schemaOverride,
        }),
      })

      const data = await response.json()

      if (!response.ok) {
        throw new Error(data.detail || 'Chat request failed')
      }

      if (data.requires_confirmation) {
        // Show confirmation modal for dangerous queries
        setPendingDanger(data)
        setMessages(prev => [...prev, { ...data, role: 'assistant' }])
      } else {
        setMessages(prev => [...prev, { ...data, role: 'assistant' }])
      }
    } catch (err) {
      setMessages(prev => [
        ...prev,
        {
          role: 'assistant',
          content: `❌ Error: ${err.message}`,
          timestamp: new Date().toISOString(),
        },
      ])
    } finally {
      setIsLoading(false)
    }
  }

  const handleConfirmDangerous = async () => {
    if (!pendingDanger) return
    setIsLoading(true)

    try {
      const response = await fetch('/api/execute', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          session_id: sessionId,
          sql: pendingDanger.sql,
          confirmed: true,
        }),
      })

      const data = await response.json()

      if (!response.ok) {
        throw new Error(data.detail || 'Execution failed')
      }

      setMessages(prev => [...prev, { ...data, role: 'assistant' }])

      // Refresh schema after dangerous operations
      const schemaRes = await fetch(`/api/schema/${sessionId}`)
      const schemaData = await schemaRes.json()
      setSchema(schemaData.schema)
    } catch (err) {
      setMessages(prev => [
        ...prev,
        {
          role: 'assistant',
          content: `❌ Execution error: ${err.message}`,
          timestamp: new Date().toISOString(),
        },
      ])
    } finally {
      setPendingDanger(null)
      setIsLoading(false)
    }
  }

  const handleCancelDangerous = () => {
    setPendingDanger(null)
    setMessages(prev => [
      ...prev,
      {
        role: 'assistant',
        content: '🛑 Query cancelled. The dangerous operation was **not** executed.',
        timestamp: new Date().toISOString(),
      },
    ])
  }

  // Show connection panel if not connected
  if (!sessionId) {
    return (
      <div className="app-root">
        <ConnectionPanel
          onConnect={handleConnect}
          isLoading={isLoading}
          modelMode={modelMode}
        />
      </div>
    )
  }

  // Show chat interface
  return (
    <div className="app-root">
      <div className="app-layout">
        {/* Header */}
        <header className="app-header">
          <div className="header-left">
            <div className="logo-sm">
              <span className="logo-icon">⚡</span>
              <span className="logo-text">SpeakSQL</span>
            </div>
            <div className="header-divider" />
            <div className="db-info">
              <span className="badge badge-success">● Connected</span>
              <span className="db-name">{dbName}</span>
              <span className="badge badge-neutral">{dbType}</span>
            </div>
          </div>
          <div className="header-right">
            <span className={`badge ${modelMode === 'model' ? 'badge-success' : modelMode === 'loading' ? 'badge-warning' : 'badge-danger'}`}>
              {modelMode === 'model' ? '🧠 LoRA Model' : modelMode === 'loading' ? '⏳ Loading Model...' : '❌ Model Error'}
            </span>
            <button
              className="btn btn-ghost btn-sm"
              onClick={() => setShowSchema(s => !s)}
              title="Toggle schema panel"
            >
              {showSchema ? '◀ Hide Schema' : '▶ Show Schema'}
            </button>
            <button className="btn btn-ghost btn-sm" onClick={handleDisconnect}>
              Disconnect
            </button>
          </div>
        </header>

        {/* Main content */}
        <div className="app-main">
          {showSchema && (
            <SchemaPanel schema={schema} dbType={dbType} />
          )}
          <ChatView
            messages={messages}
            onSend={handleSendMessage}
            isLoading={isLoading}
            isAnonymous={dbType === 'anonymous'}
          />
        </div>
      </div>

      {/* Confirmation Modal */}
      {pendingDanger && (
        <ConfirmModal
          sql={pendingDanger.sql}
          onConfirm={handleConfirmDangerous}
          onCancel={handleCancelDangerous}
        />
      )}
    </div>
  )
}

export default App
