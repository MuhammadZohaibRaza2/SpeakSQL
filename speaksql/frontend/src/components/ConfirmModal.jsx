import { useState } from 'react'

/**
 * Simple SQL highlighter (duplicated to keep component self-contained).
 */
function highlightSQL(sql) {
  if (!sql) return ''
  const keywords = /\b(SELECT|FROM|WHERE|JOIN|LEFT|RIGHT|INNER|OUTER|ON|AND|OR|NOT|IN|AS|ORDER|BY|GROUP|HAVING|LIMIT|OFFSET|INSERT|INTO|VALUES|UPDATE|SET|DELETE|DROP|CREATE|TABLE|ALTER|ADD|COLUMN|INDEX|PRIMARY|KEY|FOREIGN|REFERENCES|DISTINCT|COUNT|SUM|AVG|MAX|MIN|BETWEEN|LIKE|IS|NULL|EXISTS|UNION|ALL|CASE|WHEN|THEN|ELSE|END|ASC|DESC|TRUNCATE|CASCADE|WITH|RECURSIVE)\b/gi

  let result = sql
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')

  result = result.replace(keywords, '<span class="keyword">$1</span>')
  return result
}

export default function ConfirmModal({ sql, onConfirm, onCancel }) {
  const [confirmText, setConfirmText] = useState('')

  const isConfirmed = confirmText.toUpperCase() === 'CONFIRM'

  return (
    <div className="overlay" onClick={onCancel}>
      <div className="confirm-modal" onClick={(e) => e.stopPropagation()}>
        <div className="confirm-icon">⚠️</div>

        <h2 className="confirm-title">Dangerous Query Detected</h2>
        <p className="confirm-desc">
          This query will modify or delete data in your database. This action
          may be <strong>irreversible</strong>. Please review the SQL below and
          type <strong>CONFIRM</strong> to proceed.
        </p>

        <div className="confirm-sql-preview">
          <div className="code-block">
            <div className="code-block-header">
              <span>SQL — Review Carefully</span>
            </div>
            <pre dangerouslySetInnerHTML={{ __html: highlightSQL(sql) }} />
          </div>
        </div>

        <div className="confirm-input-area">
          <label>Type CONFIRM to proceed:</label>
          <input
            type="text"
            value={confirmText}
            onChange={(e) => setConfirmText(e.target.value)}
            placeholder="Type CONFIRM here"
            autoFocus
            spellCheck={false}
          />
        </div>

        <div className="confirm-actions">
          <button className="btn btn-secondary" onClick={onCancel}>
            Cancel
          </button>
          <button
            className="btn btn-danger"
            onClick={onConfirm}
            disabled={!isConfirmed}
          >
            🗑️ Execute Dangerous Query
          </button>
        </div>
      </div>
    </div>
  )
}
