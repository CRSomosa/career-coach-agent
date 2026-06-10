# Career Coach AI Agent

An AI-powered career coaching agent built with **Claude (Anthropic)**, **LangChain**, and **ChromaDB**. Users chat in real time via a web interface backed by a WebSocket API, with every response grounded in a curated career knowledge base through RAG (Retrieval-Augmented Generation).

---

## Architecture

```
┌────────────────────┐     WebSocket (ws://)     ┌──────────────────────────────────────────┐
│  Web Browser       │ ◄────────────────────────► │          FastAPI Backend                 │
│  (index.html)      │                             │                                          │
│                    │                             │   ┌─────────────────────────────────┐   │
│  • WebSocket client│                             │   │      LangChain Agent             │   │
│  • Markdown render │                             │   │  (create_tool_calling_agent)     │   │
│  • Typing indicator│                             │   │  + ConversationBufferMemory      │   │
└────────────────────┘                             │   └──────────────┬──────────────────┘   │
                                                   │                  │                       │
                                                   │        ┌─────────┴──────────┐            │
                                                   │        │                    │            │
                                                   │  ┌─────▼──────┐  ┌─────────▼──────┐    │
                                                   │  │ Claude API │  │   ChromaDB      │    │
                                                   │  │ (Anthropic)│  │ + HuggingFace  │    │
                                                   │  │ claude-    │  │   Embeddings   │    │
                                                   │  │ sonnet-4-6 │  │ (all-MiniLM)  │    │
                                                   │  └────────────┘  └────────────────┘    │
                                                   └──────────────────────────────────────────┘
```

## Tech Stack

| Layer | Technology | Why |
|---|---|---|
| LLM | Claude Sonnet (Anthropic) | Best-in-class reasoning; native tool-calling API |
| Agent Framework | LangChain 0.3 (LCEL) | `create_tool_calling_agent` + `AgentExecutor` |
| Vector Store | ChromaDB | Lightweight, persistent, no external service needed |
| Embeddings | `all-MiniLM-L6-v2` (HuggingFace) | Fast, local, strong semantic similarity |
| Backend | FastAPI + WebSockets | Async-first; clean REST + real-time chat |
| Frontend | Vanilla JS + HTML/CSS | Zero dependencies; fully self-contained |

## Features

- **RAG pipeline** — every response is grounded in the career knowledge base, reducing hallucination
- **Tool-calling agent** — Claude decides when to search the knowledge base vs. answer directly
- **Conversation memory** — maintains context across the entire session (last 10 turns)
- **WebSocket chat** — real-time responses with typing indicators
- **Auto-ingestion** — ChromaDB is populated automatically on first run; add docs and re-ingest to expand
- **Session management** — isolated agent state per user; extensible to Redis for multi-instance

---

## Quick Start

### Prerequisites

- Python 3.11+
- An Anthropic API key — [get one here](https://console.anthropic.com)

### 1. Clone and install

```bash
git clone https://github.com/your-username/career-coach-agent
cd career-coach-agent

python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

pip install -r requirements.txt
```

### 2. Configure

```bash
cp .env.example .env
# Edit .env — paste your ANTHROPIC_API_KEY
```

### 3. Run

```bash
cd backend
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

Open **http://localhost:8000** — the knowledge base auto-ingests on first startup (~30 seconds).

---

## Project Structure

```
career-coach-agent/
├── backend/
│   ├── main.py                  # FastAPI app — REST + WebSocket endpoints
│   ├── agent.py                 # LangChain tool-calling agent (Claude)
│   ├── rag.py                   # ChromaDB vector store + HuggingFace embeddings
│   └── knowledge_base/
│       ├── resume_tips.md       # ATS optimization, formatting, achievement bullets
│       ├── interview_prep.md    # STAR method, behavioral questions, research tips
│       ├── job_search.md        # Job boards, LinkedIn, networking, recruiter strategy
│       ├── career_transitions.md# Pivot planning, transferable skills, timelines
│       └── salary_negotiation.md# Research, scripts, counteroffers, competing offers
├── frontend/
│   └── index.html               # Self-contained web chat UI (WebSocket + Markdown)
├── requirements.txt
├── .env.example
└── README.md
```

---

## API Reference

| Endpoint | Method | Description |
|---|---|---|
| `/health` | GET | Health check — returns status + active session count |
| `/sessions` | POST | Create a new chat session; returns `session_id` |
| `/sessions/{id}/info` | GET | Session metadata (exists, message count) |
| `/ws/{session_id}` | WebSocket | Real-time chat channel |
| `/` | GET | Serve the web chat UI |

### WebSocket Protocol

**Client → Server**
```json
{ "message": "How do I negotiate a higher salary?" }
```

**Server → Client**
```json
// Typing indicator (sent first)
{ "type": "typing" }

// Assistant response
{ "type": "message", "role": "assistant", "content": "Great question! ..." }

// Error
{ "type": "error", "content": "Agent error: ..." }
```

---

## Extending the Knowledge Base

Add `.md` files to `backend/knowledge_base/`, then re-ingest:

```bash
cd backend
python -c "import shutil; shutil.rmtree('chroma_db', ignore_errors=True)"
python -c "from rag import ingest_documents; ingest_documents()"
```

---

## Adding New Agent Tools

In `backend/agent.py`, add to `self.tools`:

```python
from langchain.tools import tool

@tool
def job_market_tool(query: str) -> str:
    """Search current job market trends and in-demand skills."""
    # Integrate with an external API (e.g., LinkedIn, Bureau of Labor Statistics)
    return results

self.tools = [rag_tool, job_market_tool]
```

---

## Switching the LLM

```python
# Faster + cheaper (for high-volume or lower-stakes interactions)
self.llm = ChatAnthropic(model="claude-haiku-4-5-20251001", ...)

# OpenAI GPT-4o (requires langchain-openai)
from langchain_openai import ChatOpenAI
self.llm = ChatOpenAI(model="gpt-4o", ...)

# Local model via Ollama (no API key)
from langchain_community.llms import Ollama
self.llm = Ollama(model="llama3.2")
```

---

## Deployment

### Docker

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
WORKDIR /app/backend
EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
```

```bash
docker build -t career-coach-agent .
docker run -p 8000:8000 -e ANTHROPIC_API_KEY=your_key career-coach-agent
```

### DigitalOcean App Platform

1. Push to GitHub
2. Create App → connect repo
3. Set environment variable: `ANTHROPIC_API_KEY`
4. Run command: `cd backend && uvicorn main:app --host 0.0.0.0 --port 8080`
5. Set port: `8080`

### AWS EC2

```bash
# On EC2 instance (Ubuntu 22.04)
sudo apt update && sudo apt install python3-pip python3-venv nginx -y
git clone https://github.com/your-username/career-coach-agent /opt/career-coach
cd /opt/career-coach && python3 -m venv venv
source venv/bin/activate && pip install -r requirements.txt

# Set up as a systemd service
sudo nano /etc/systemd/system/career-coach.service
# [Unit] Description=Career Coach Agent
# [Service] WorkingDirectory=/opt/career-coach/backend
#           ExecStart=/opt/career-coach/venv/bin/uvicorn main:app --host 127.0.0.1 --port 8000
#           Environment=ANTHROPIC_API_KEY=your_key
# [Install] WantedBy=multi-user.target

sudo systemctl enable career-coach && sudo systemctl start career-coach

# Nginx reverse proxy
sudo nano /etc/nginx/sites-available/career-coach
# server { listen 80; location / { proxy_pass http://127.0.0.1:8000; proxy_http_version 1.1; proxy_set_header Upgrade $http_upgrade; proxy_set_header Connection "upgrade"; } }
sudo ln -s /etc/nginx/sites-available/career-coach /etc/nginx/sites-enabled/
sudo systemctl reload nginx
```

### Production Recommendations

- Replace in-memory session store with **Redis** (`redis-py`)
- Add **rate limiting** per session/IP (e.g., `slowapi`)
- Set up **HTTPS** via Certbot (Let's Encrypt) or a CDN
- Use `--workers 4` with `uvicorn` behind **gunicorn** for multi-process handling
- Stream responses via `streaming=True` on `ChatAnthropic` for faster perceived latency

---

## License

MIT
