import { useState } from 'react'

export default function SchemaPanel({ schema, dbType }) {
  const [expanded, setExpanded] = useState({})

  const tableNames = Object.keys(schema || {})

  const toggleTable = (name) => {
    setExpanded(prev => ({ ...prev, [name]: !prev[name] }))
  }

  if (tableNames.length === 0) {
    return (
      <aside className="schema-panel">
        <div className="schema-header">
          <span>📁</span>
          <h3>Schema</h3>
        </div>
        <div className="schema-empty">
          {dbType === 'anonymous'
            ? 'No schema loaded.\nProvide your schema in the chat.'
            : 'No tables found in this database.'}
        </div>
      </aside>
    )
  }

  return (
    <aside className="schema-panel">
      <div className="schema-header">
        <span>📁</span>
        <h3>Schema</h3>
        <span className="badge badge-neutral" style={{ marginLeft: 'auto' }}>
          {tableNames.length} {tableNames.length === 1 ? 'table' : 'tables'}
        </span>
      </div>

      <div className="schema-body">
        {tableNames.map((tableName) => {
          const table = schema[tableName]
          const isOpen = expanded[tableName] || false

          return (
            <div key={tableName} className="schema-table">
              <div
                className="schema-table-header"
                onClick={() => toggleTable(tableName)}
              >
                <span className={`schema-table-toggle ${isOpen ? 'open' : ''}`}>▶</span>
                <span className="schema-table-name">{tableName}</span>
                <span className="schema-table-count">
                  {table.columns?.length || 0} cols
                </span>
              </div>

              {isOpen && table.columns && (
                <div className="schema-columns">
                  {table.columns.map((col, idx) => {
                    const isPK = table.primary_keys?.includes(col.name)
                    const fk = table.foreign_keys?.find(f => f.column === col.name)

                    return (
                      <div key={idx} className="schema-column">
                        <span className="schema-col-name">{col.name}</span>
                        <span className="schema-col-type">{col.type}</span>
                        {isPK && <span className="schema-col-pk">PK</span>}
                        {fk && (
                          <span className="schema-col-fk" title={`→ ${fk.references_table}.${fk.references_column}`}>
                            FK
                          </span>
                        )}
                      </div>
                    )
                  })}
                </div>
              )}
            </div>
          )
        })}
      </div>
    </aside>
  )
}
