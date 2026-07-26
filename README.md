# SpeakSQL

SpeakSQL is a natural-language-to-SQL web app that turns plain English questions into database queries. It uses a FastAPI backend, a React + Vite frontend, and local model fine-tuning assets for the SQL generation workflow.

## Features

- Natural language to SQL query generation
- FastAPI backend for API and model orchestration
- React frontend for chat-style interaction 
- Notebook-based data prep, evaluation, and fine-tuning experiments

## Requirements 
 
- Python 3.11
- Node.js 18+
- MongoDB Atlas connection string for backend access

## Setup

### 1) Python environment

Create and activate a virtual environment at the workspace root:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
```

Install backend dependencies:

```bash
pip install fastapi uvicorn pydantic psycopg2-binary pymongo torch transformers peft accelerate "numpy<2"
```

### 2) Frontend dependencies

```bash
cd speaksql/frontend
npm install
```

## Run

### Backend

From the backend folder, start the API server. The example below uses a smaller model that is more practical on macOS:

```bash
cd speaksql/backend
SPEAKSQL_BASE_MODEL="Qwen/Qwen2.5-Coder-0.5B-Instruct" ../../.venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000
```

### Frontend

```bash
cd speaksql/frontend
npm run dev
```

Open the app at:

- http://localhost:5173

## Database Connection

Use a MongoDB Atlas connection string in this format:

```text
mongodb+srv://<REDACTED>@<cluster-host>/<db>?retryWrites=true&w=majority&appName=<appName>
```

Example (redacted format):

```text
mongodb+srv://<REDACTED>@cluster0.xxxxx.mongodb.net/<db>?retryWrites=true&w=majority&appName=<appName>
```

Security note: never commit real database credentials or full production URIs to this repository.

## Project Layout

- `speaksql/backend/` backend API and model integration
- `speaksql/frontend/` Vite app and UI components
- `speaksql-ft-*.ipynb` notebooks for fine-tuning, data prep, and evaluation
- `results/` generated adapters, checkpoints, and cached artifacts

## Notes

- The default LoRA adapter was trained on a larger base model. If you have enough RAM, you can remove the `SPEAKSQL_BASE_MODEL` override and use the original base model.
- Generated checkpoints, caches, and local environment files should stay out of version control.

## Muhammad Zohaib Raza
