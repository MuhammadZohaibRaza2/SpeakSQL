import { useState } from 'react'

export default function ConnectionPanel({ onConnect, isLoading, modelMode }) {
  const [dbType, setDbType] = useState(null)
  const [connectionString, setConnectionString] = useState('')

  const placeholders = {
    postgresql: 'postgresql://user:password@localhost:5432/mydb',
    mongodb: 'mongodb://user:password@localhost:27017/mydb',
  }

  const handleSubmit = (e) => {
    e.preventDefault()
    if (!dbType || !connectionString.trim()) return
    onConnect({ dbType, connectionString: connectionString.trim() })
  }

  const handleAnonymous = () => {
    onConnect({ anonymous: true })
  }

  return (
    <div className="connection-screen">
      <div className="connection-content">
        {/* Logo */}
        <div className="logo-area">
          <h1 className="logo-main">
            <span className="logo-bolt">⚡</span>
            SpeakSQL
          </h1>
          <p className="logo-subtitle">Talk to your database in plain English</p>
          <div className="model-badge-area">
            <span className={`badge ${modelMode === 'model' ? 'badge-success' : modelMode === 'loading' ? 'badge-warning' : modelMode === 'offline' ? 'badge-danger' : 'badge-danger'}`}>
              {modelMode === 'model' ? '🧠 LoRA Model Active' : modelMode === 'loading' ? '⏳ Model Loading...' : modelMode === 'offline' ? '⚠ Backend Offline' : '❌ Model Error'}
            </span>
          </div>
        </div>

        {/* DB Type Selector */}
        <div className="db-selector">
          <div
            className={`card card-interactive db-card ${dbType === 'postgresql' ? 'selected' : ''}`}
            onClick={() => setDbType('postgresql')}
          >
            <span className="db-card-icon">🐘</span>
            <div className="db-card-name">PostgreSQL</div>
            <div className="db-card-desc">Relational database</div>
          </div>
          <div
            className={`card card-interactive db-card ${dbType === 'mongodb' ? 'selected' : ''}`}
            onClick={() => setDbType('mongodb')}
          >
            <span className="db-card-icon">🍃</span>
            <div className="db-card-name">MongoDB</div>
            <div className="db-card-desc">Document database</div>
          </div>
        </div>

        {/* Connection Form */}
        {dbType && (
          <form className="connection-form" onSubmit={handleSubmit}>
            <div className="input-with-hint">
              <label>Connection String</label>
              <input
                type="text"
                className="input input-mono"
                placeholder={placeholders[dbType]}
                value={connectionString}
                onChange={(e) => setConnectionString(e.target.value)}
                autoFocus
                spellCheck={false}
              />
              <span className="input-hint">
                {dbType === 'postgresql'
                  ? 'Format: postgresql://user:pass@host:port/dbname'
                  : 'Format: mongodb://user:pass@host:port/dbname'}
              </span>
            </div>
            <div className="connection-actions">
              <button
                type="submit"
                className="btn btn-primary btn-lg"
                disabled={!connectionString.trim() || isLoading}
              >
                {isLoading ? (
                  <>
                    <span className="spinner" />
                    Connecting...
                  </>
                ) : (
                  '→ Connect & Fetch Schema'
                )}
              </button>
            </div>
          </form>
        )}

        {/* Divider */}
        <div className="anon-divider">
          <span>or continue without a database</span>
        </div>

        {/* Anonymous Mode */}
        <div className="anon-btn">
          <button
            className="btn btn-secondary btn-lg"
            onClick={handleAnonymous}
            disabled={isLoading}
          >
            👻 Anonymous Mode — Paste Your Own Schema
          </button>
        </div>
      </div>
    </div>
  )
}
