"""
FastAPI backend for the Career Coach Agent.

Endpoints:
  GET  /health              — health check
  POST /sessions            — create a new chat session
  GET  /sessions/{id}/info  — session metadata
  WS   /ws/{session_id}     — WebSocket chat (main interface)
  GET  /                    — serve the web chat UI

WebSocket message protocol:
  Client → Server: {"message": "user text here"}
  Server → Client: {"type": "message",  "role": "assistant", "content": "..."}
                   {"type": "typing"}   — agent is processing
                   {"type": "error",    "content": "error description"}
"""

import io
import json
import os
import uuid
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, File, HTTPException, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from agent import CareerCoachAgent
from cv_generator import generate_resume_docx

# ─── App setup ────────────────────────────────────────────────────────────────

app = FastAPI(
    title="Career Coach Agent",
    description="AI career coaching powered by Claude + RAG (ChromaDB + LangChain)",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],   # Restrict in production: ["https://yourdomain.com"]
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory session store.
# For production: replace with Redis or a database-backed store.
sessions: dict[str, CareerCoachAgent] = {}

# ─── REST endpoints ───────────────────────────────────────────────────────────

@app.get("/health", tags=["System"])
async def health_check():
    """Service health check — used by load balancers and uptime monitors."""
    return {"status": "healthy", "service": "career-coach-agent", "sessions": len(sessions)}


@app.post("/sessions", tags=["Sessions"])
async def create_session():
    """Create a new chat session and return its ID.

    The client stores this ID and uses it to connect via WebSocket.
    """
    session_id = str(uuid.uuid4())
    sessions[session_id] = CareerCoachAgent()
    return {"session_id": session_id}


@app.get("/sessions/{session_id}/info", tags=["Sessions"])
async def session_info(session_id: str):
    """Return basic info about a session."""
    if session_id not in sessions:
        return {"exists": False}
    agent = sessions[session_id]
    return {
        "exists": True,
        "session_id": session_id,
        "messages": len(agent.chat_history),
    }

# ─── Document upload ─────────────────────────────────────────────────────────

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt"}
MAX_FILE_SIZE = 5 * 1024 * 1024  # 5 MB


@app.post("/upload", tags=["Documents"])
async def upload_document(file: UploadFile = File(...)):
    """Extract text from a PDF, DOCX, or TXT file.

    Returns the filename, extracted text, and character count.
    The client can paste the text into the chat input for the agent to review.
    """
    suffix = Path(file.filename).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{suffix}'. Upload a PDF, DOCX, or TXT file.",
        )

    content = await file.read()

    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail=f"File too large ({len(content) // 1024} KB). Maximum is 5 MB.",
        )

    try:
        if suffix == ".pdf":
            import pypdf
            reader = pypdf.PdfReader(io.BytesIO(content))
            text = "\n".join(
                page.extract_text() or "" for page in reader.pages
            ).strip()

        elif suffix == ".docx":
            import docx
            doc = docx.Document(io.BytesIO(content))
            text = "\n".join(
                p.text for p in doc.paragraphs if p.text.strip()
            )

        else:  # .txt
            text = content.decode("utf-8", errors="replace")

    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to extract text: {str(exc)}",
        )

    if not text.strip():
        raise HTTPException(
            status_code=422,
            detail="No text could be extracted from the file. It may be scanned/image-only.",
        )

    return {
        "filename": file.filename,
        "text": text,
        "chars": len(text),
    }


# ─── WebSocket chat ───────────────────────────────────────────────────────────

WELCOME_MESSAGE = (
    "Hi! I'm your AI Career Coach 👋  I can help with:\n\n"
    "• **Resume reviews** and ATS optimization\n"
    "• **Interview prep** (behavioral, technical, salary questions)\n"
    "• **Job search strategy** and LinkedIn optimization\n"
    "• **Career transitions** and skill-gap planning\n"
    "• **Salary negotiation** scripts and research\n\n"
    "What are you working on today?"
)


@app.websocket("/ws/{session_id}")
async def websocket_chat(websocket: WebSocket, session_id: str):
    """Real-time WebSocket chat with the Career Coach Agent.

    Auto-creates a session if the ID isn't recognized (supports direct WS connect).
    """
    await websocket.accept()

    # Create agent if session doesn't exist
    if session_id not in sessions:
        sessions[session_id] = CareerCoachAgent()

    agent = sessions[session_id]

    # Send welcome message on connection
    await websocket.send_text(json.dumps({
        "type": "message",
        "role": "assistant",
        "content": WELCOME_MESSAGE,
    }))

    try:
        while True:
            raw = await websocket.receive_text()

            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                await websocket.send_text(json.dumps({
                    "type": "error",
                    "content": "Invalid JSON — send: {\"message\": \"your text\"}",
                }))
                continue

            user_input = data.get("message", "").strip()
            if not user_input:
                continue

            # Typing indicator — client shows a "..." animation while processing
            await websocket.send_text(json.dumps({"type": "typing"}))

            try:
                response = await agent.chat(user_input)
            except Exception as exc:
                await websocket.send_text(json.dumps({
                    "type": "error",
                    "content": f"Agent error: {str(exc)}",
                }))
                continue

            await websocket.send_text(json.dumps({
                "type": "message",
                "role": "assistant",
                "content": response,
            }))

    except WebSocketDisconnect:
        # Client disconnected — session stays in memory for potential reconnect
        pass

# ─── CV Generator ─────────────────────────────────────────────────────────────

# ── Pydantic models ───────────────────────────────────────────────────────────

class PersonalInfo(BaseModel):
    name: str
    target_role: Optional[str] = ""
    location: Optional[str] = ""
    email: Optional[str] = ""
    phone: Optional[str] = ""
    linkedin: Optional[str] = ""
    github: Optional[str] = ""
    portfolio: Optional[str] = ""

class SkillsInput(BaseModel):
    languages: Optional[str] = ""
    frameworks: Optional[str] = ""
    ai_ml: Optional[str] = ""
    cloud: Optional[str] = ""
    tools: Optional[str] = ""

class ExperienceEntry(BaseModel):
    company: Optional[str] = ""
    role: Optional[str] = ""
    location: Optional[str] = ""
    dates: Optional[str] = ""
    raw_description: Optional[str] = ""

class ProjectEntry(BaseModel):
    name: Optional[str] = ""
    stack: Optional[str] = ""
    url: Optional[str] = ""
    raw_description: Optional[str] = ""

class EducationEntry(BaseModel):
    institution: Optional[str] = ""
    degree: Optional[str] = ""
    year: Optional[str] = ""
    gpa: Optional[str] = ""

class CertEntry(BaseModel):
    name: Optional[str] = ""
    issuer: Optional[str] = ""
    year: Optional[str] = ""

class CVGenerateRequest(BaseModel):
    personal: PersonalInfo
    summary_keywords: Optional[str] = ""
    skills: SkillsInput
    experience: List[ExperienceEntry] = []
    projects: List[ProjectEntry] = []
    education: List[EducationEntry] = []
    certifications: List[CertEntry] = []
    experience_level: str = "junior"

# ── Endpoints ─────────────────────────────────────────────────────────────────

CV_SYSTEM_PROMPT = """You are an expert resume writer specialising in ATS-optimised, Harvard-format tech resumes.

Rules you MUST follow:
1. Every bullet uses the Harvard formula: [Strong Action Verb] + [what/how] + [measurable result or scale].
   Infer plausible metrics when none are given (e.g. "reduced build time ~30%", "serving 10k+ users").
2. Summary: 3–4 sentences. Specific, metric-driven, keyword-rich for the target role.
3. Project bullets (2–3 each): one on what it does technically, one on a key decision/architecture, one on outcome.
4. Experience bullets (3–4 each): action-driven, past tense, no personal pronouns.
5. Keep language concise — no filler words, no "responsible for", no "helped with".

Return ONLY valid JSON — no markdown fences, no explanation. Schema:
{
  "summary": "...",
  "experience": [
    {"company":"...","role":"...","location":"...","dates":"...","bullets":["...","...","..."]}
  ],
  "projects": [
    {"name":"...","stack":"...","url":"...","bullets":["...","..."]}
  ]
}"""


@app.post("/api/generate-cv", tags=["CV Generator"])
async def generate_cv(req: CVGenerateRequest):
    """Call Claude to enhance raw CV content; return polished structured JSON."""
    import anthropic as anthropic_sdk

    client = anthropic_sdk.AsyncAnthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

    user_msg = f"""Target Role: {req.personal.target_role or 'not specified'}
Summary Keywords / Notes: {req.summary_keywords or 'none'}

Work Experience:
{json.dumps([e.model_dump() for e in req.experience], indent=2)}

Projects:
{json.dumps([p.model_dump() for p in req.projects], indent=2)}

Skills:
{json.dumps(req.skills.model_dump(), indent=2)}"""

    message = await client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=2500,
        system=CV_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_msg}],
    )

    raw = message.content[0].text.strip()
    # Strip accidental markdown code fences
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.rsplit("```", 1)[0]

    try:
        enhanced = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise HTTPException(500, f"Claude returned invalid JSON: {exc}")

    # Merge Claude's output with the user's static fields
    return {
        "personal": req.personal.model_dump(),
        "summary": enhanced.get("summary", ""),
        "skills": {
            "Languages":              req.skills.languages,
            "Frameworks & Libraries": req.skills.frameworks,
            "AI / ML":                req.skills.ai_ml,
            "Cloud & DevOps":         req.skills.cloud,
            "Tools":                  req.skills.tools,
        },
        "experience":      enhanced.get("experience", []),
        "projects":        enhanced.get("projects", []),
        "education":       [e.model_dump() for e in req.education],
        "certifications":  [c.model_dump() for c in req.certifications],
        "experience_level": req.experience_level,
    }


@app.post("/api/download-cv", tags=["CV Generator"])
async def download_cv(request: Request):
    """Accept structured CV JSON and return a .docx file download."""
    data = await request.json()
    try:
        docx_bytes = generate_resume_docx(data)
    except Exception as exc:
        raise HTTPException(500, f"DOCX generation failed: {exc}")

    safe_name = (data.get("personal", {}).get("name") or "Resume").replace(" ", "_")
    return Response(
        content=docx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}_Resume.docx"'},
    )


# ─── Frontend serving ─────────────────────────────────────────────────────────

FRONTEND_DIR = Path(__file__).parent.parent / "frontend"

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

    @app.get("/", include_in_schema=False)
    async def serve_ui():
        return FileResponse(str(FRONTEND_DIR / "index.html"))

    @app.get("/cv-generator", include_in_schema=False)
    async def serve_cv_generator():
        return FileResponse(str(FRONTEND_DIR / "cv-generator.html"))
