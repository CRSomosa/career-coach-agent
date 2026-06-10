@echo off
echo ============================================
echo   Career Coach Agent — GitHub Setup
echo ============================================
echo.

cd /d "%~dp0"

echo [1/5] Initializing git repository...
git init
git checkout -b main

echo.
echo [2/5] Creating .gitignore and staging files...
git add .

echo.
echo [3/5] Making initial commit...
git -c user.name="CRSomosa" -c user.email="pipe2017.28@gmail.com" commit -m "feat: initial commit — Career Coach Agent

- FastAPI backend with WebSocket real-time chat
- LangChain tool-calling agent powered by Claude (Anthropic)
- ChromaDB RAG pipeline with HuggingFace embeddings
- Career knowledge base: resume, interviews, job search, salary, transitions
- Web chat UI with typing indicators and Markdown rendering
- Docker + DigitalOcean + AWS deployment guides"

echo.
echo [4/5] Opening GitHub to create the repo...
echo  ^> Name it: career-coach-agent
echo  ^> Set it to Public
echo  ^> Do NOT check "Add a README" (we already have one)
echo.
start https://github.com/new
echo.
pause -n 1
echo Waiting for you to create the repo on GitHub...
pause

echo.
echo [5/5] Adding remote and pushing...
git remote add origin https://github.com/CRSomosa/career-coach-agent.git
git push -u origin main

echo.
echo ============================================
echo   Done! Your repo is live at:
echo   https://github.com/CRSomosa/career-coach-agent
echo ============================================
pause
