"""
SpeakSQL — FastAPI Backend
Main application with all API routes, session management, and CORS.
"""

import os
import uuid
import threading
from datetime import datetime
from typing import Optional

# Fix OpenMP conflict on macOS
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from db_connector import PostgresConnector, MongoConnector
from model_service import ModelService, is_dangerous_sql

# ============================================================
# App Setup
# ============================================================
app = FastAPI(title="SpeakSQL API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ============================================================
# In-Memory State (No Persistent DB)
# ============================================================

# Session store: session_id -> { connector, db_type, schema, schema_ddl, db_name }
sessions: dict = {}

# Chat history: session_id -> [{ role, content, sql, results, timestamp, is_dangerous }]
chat_histories: dict = {}

# Initialize model service (loads the real LoRA model in a background thread)
print("🚀 Initializing SpeakSQL Model Service...")
model_service = ModelService()


def _bg_load():
    """Background model loader — server starts immediately while model loads."""
    model_service.load_model()
    print(f"📦 Model mode: {model_service.get_mode()}")


_loader_thread = threading.Thread(target=_bg_load, daemon=True)
_loader_thread.start()


# ============================================================
# Pydantic Models
# ============================================================

class ConnectRequest(BaseModel):
    db_type: str  # "postgresql" or "mongodb"
    connection_string: str


class ChatRequest(BaseModel):
    session_id: str
    message: str
    schema_override: Optional[str] = None  # For anonymous mode


class ExecuteRequest(BaseModel):
    session_id: str
    sql: str
    confirmed: bool = False


class DisconnectRequest(BaseModel):
    session_id: str


# ============================================================
# API Routes
# ============================================================

@app.get("/api/status")
async def get_status():
    """Health check and model status."""
    return {
        "status": "ok",
        "model_mode": model_service.get_mode(),
        "active_sessions": len(sessions),
    }


@app.post("/api/connect")
async def connect_database(req: ConnectRequest):
    """Connect to a PostgreSQL or MongoDB database and auto-fetch schema."""
    session_id = str(uuid.uuid4())

    if req.db_type == "postgresql":
        connector = PostgresConnector(req.connection_string)
    elif req.db_type == "mongodb":
        connector = MongoConnector(req.connection_string)
    else:
        raise HTTPException(status_code=400, detail="db_type must be 'postgresql' or 'mongodb'")

    # Connect
    result = connector.connect()
    if not result["success"]:
        raise HTTPException(status_code=400, detail=result["message"])

    # Auto-fetch schema
    schema = connector.fetch_schema()
    schema_ddl = connector.schema_to_ddl(schema)

    # Store session
    sessions[session_id] = {
        "connector": connector,
        "db_type": req.db_type,
        "schema": schema,
        "schema_ddl": schema_ddl,
        "db_name": result.get("db_name", "unknown"),
    }

    # Init chat history
    chat_histories[session_id] = []

    return {
        "session_id": session_id,
        "message": result["message"],
        "db_name": result.get("db_name", "unknown"),
        "db_type": req.db_type,
        "schema": schema,
        "table_count": len(schema),
    }


@app.post("/api/connect/anonymous")
async def connect_anonymous():
    """Create a session for anonymous mode (no database connection)."""
    session_id = str(uuid.uuid4())

    sessions[session_id] = {
        "connector": None,
        "db_type": "anonymous",
        "schema": {},
        "schema_ddl": "",
        "db_name": "Anonymous Mode",
    }

    chat_histories[session_id] = []

    return {
        "session_id": session_id,
        "message": "Anonymous session created. Provide your schema in the chat.",
        "db_name": "Anonymous Mode",
        "db_type": "anonymous",
        "schema": {},
        "table_count": 0,
    }


@app.post("/api/disconnect")
async def disconnect_database(req: DisconnectRequest):
    """Disconnect from the database and clean up session."""
    session = sessions.get(req.session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    if session["connector"]:
        session["connector"].disconnect()

    del sessions[req.session_id]
    if req.session_id in chat_histories:
        del chat_histories[req.session_id]

    return {"message": "Disconnected successfully"}


@app.get("/api/schema/{session_id}")
async def get_schema(session_id: str):
    """Get the schema for a session."""
    session = sessions.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    return {
        "schema": session["schema"],
        "schema_ddl": session["schema_ddl"],
        "db_type": session["db_type"],
        "db_name": session["db_name"],
    }


@app.post("/api/chat")
async def chat(req: ChatRequest):
    """
    Process a natural language query:
    1. Generate SQL using the model
    2. Check if dangerous
    3. Execute if safe
    4. Return results
    """
    session = sessions.get(req.session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    # Determine schema to use
    if req.schema_override:
        # Anonymous mode: user provided schema
        schema_ddl = req.schema_override
        # Update session schema for context
        session["schema_ddl"] = schema_ddl
    else:
        schema_ddl = session["schema_ddl"]

    if not schema_ddl:
        # Add to history
        msg = {
            "role": "assistant",
            "content": "I don't have a database schema yet. Please connect to a database or provide your schema in the message.",
            "sql": None,
            "results": None,
            "timestamp": datetime.now().isoformat(),
            "is_dangerous": False,
        }
        chat_histories[req.session_id].append({"role": "user", "content": req.message, "timestamp": datetime.now().isoformat()})
        chat_histories[req.session_id].append(msg)
        return msg

    # Add user message to history
    user_msg = {
        "role": "user",
        "content": req.message,
        "timestamp": datetime.now().isoformat(),
    }
    chat_histories[req.session_id].append(user_msg)

    # Generate SQL
    history = chat_histories.get(req.session_id, [])
    generated_sql = model_service.generate_sql(
        schema=schema_ddl,
        question=req.message,
        chat_history=history,
        db_type=session["db_type"],
    )

    # Check if dangerous
    dangerous = is_dangerous_sql(generated_sql)

    if dangerous:
        # Don't execute — ask for confirmation
        assistant_msg = {
            "role": "assistant",
            "content": "⚠️ This query modifies data and requires your confirmation before execution.",
            "sql": generated_sql,
            "results": None,
            "timestamp": datetime.now().isoformat(),
            "is_dangerous": True,
            "requires_confirmation": True,
        }
        chat_histories[req.session_id].append(assistant_msg)
        return assistant_msg

    # Safe query — execute if we have a real connection
    results = None
    if session["connector"] and session["db_type"] != "anonymous":
        results = session["connector"].execute_query(generated_sql)

    assistant_msg = {
        "role": "assistant",
        "content": "Here's the generated query and results:",
        "sql": generated_sql,
        "results": results,
        "timestamp": datetime.now().isoformat(),
        "is_dangerous": False,
        "requires_confirmation": False,
    }
    chat_histories[req.session_id].append(assistant_msg)
    return assistant_msg


@app.post("/api/execute")
async def execute_confirmed(req: ExecuteRequest):
    """Execute a previously generated dangerous query after user confirmation."""
    session = sessions.get(req.session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    if not req.confirmed:
        raise HTTPException(status_code=400, detail="You must confirm this action")

    if not session["connector"] or session["db_type"] == "anonymous":
        return {
            "role": "assistant",
            "content": "Cannot execute in anonymous mode. Connect to a real database first.",
            "sql": req.sql,
            "results": None,
            "timestamp": datetime.now().isoformat(),
            "is_dangerous": True,
        }

    results = session["connector"].execute_query(req.sql)

    assistant_msg = {
        "role": "assistant",
        "content": "✅ Dangerous query executed after confirmation.",
        "sql": req.sql,
        "results": results,
        "timestamp": datetime.now().isoformat(),
        "is_dangerous": True,
    }
    chat_histories[req.session_id].append(assistant_msg)

    # Refresh schema after dangerous operations (structure may have changed)
    try:
        session["schema"] = session["connector"].fetch_schema()
        session["schema_ddl"] = session["connector"].schema_to_ddl(session["schema"])
    except Exception:
        pass

    return assistant_msg


@app.get("/api/history/{session_id}")
async def get_history(session_id: str):
    """Get chat history for a session."""
    if session_id not in chat_histories:
        raise HTTPException(status_code=404, detail="Session not found")

    return {"history": chat_histories[session_id]}


# ============================================================
# Run
# ============================================================
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=False)
