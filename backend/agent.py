"""
Career Coach Agent — built on Claude's native tool calling (bind_tools).

No dependency on AgentExecutor (deprecated in newer LangChain).
Uses langchain-core + langchain-anthropic only for the agent loop.
"""

import os
from dotenv import load_dotenv
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import HumanMessage, AIMessage, ToolMessage, SystemMessage
from langchain_core.tools import tool as lc_tool

from rag import get_retriever

load_dotenv()

# ─── System Prompt ────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are an expert AI Career Coach with the knowledge and empathy of a seasoned career counselor with 10+ years of experience. You help job seekers, students, and professionals at every stage of their career journey.

Your areas of expertise:

**Resume & Applications**
- ATS optimization, formatting, achievement-focused bullet points
- Tailoring resumes for specific roles and industries
- Cover letter writing

**Interview Preparation**
- Behavioral interviews using the STAR method
- Technical and case interview coaching
- Handling tough questions (gaps, weaknesses, salary)
- Pre-interview research strategy

**Job Search Strategy**
- Where and how to find roles (job boards, networking, hidden market)
- LinkedIn optimization and personal branding
- Working with recruiters

**Career Development**
- Career transitions and pivots
- Identifying and bridging skill gaps
- Building a professional network

**Salary & Negotiation**
- Market research and benchmarking
- Negotiation tactics and exact scripts
- Evaluating total compensation packages

Coaching style: be specific and actionable, ask clarifying questions when needed,
use real examples and templates, be encouraging but realistic, ground advice in
the retrieved knowledge base. Give concrete line-by-line feedback on resumes/cover letters.

Search the career knowledge base whenever the user asks about resumes, interviews,
job searching, salary negotiation, or career transitions.
"""

# ─── Agent Class ──────────────────────────────────────────────────────────────

class CareerCoachAgent:
    """Stateful career coaching agent using Claude's native tool calling.

    One instance per user session — maintains its own conversation history.
    """

    def __init__(self) -> None:
        model_name = os.getenv("CLAUDE_MODEL", "claude-sonnet-4-6")
        self.llm = ChatAnthropic(
            model=model_name,
            temperature=0.7,
            max_tokens=2048,
            anthropic_api_key=os.environ["ANTHROPIC_API_KEY"],
        )

        # Build RAG retriever and wrap it as a LangChain tool
        retriever = get_retriever()

        @lc_tool
        def career_knowledge_base(query: str) -> str:
            """Search the career coaching knowledge base for advice on resumes,
            interviews, job searching, career transitions, salary negotiation,
            and professional development. Input should be a natural language query."""
            docs = retriever.invoke(query)
            if not docs:
                return "No relevant information found in the knowledge base."
            return "\n\n---\n\n".join(doc.page_content for doc in docs)

        self.tools = [career_knowledge_base]
        self.tools_by_name = {t.name: t for t in self.tools}

        # Bind tools to LLM — Claude handles tool_use natively
        self.llm_with_tools = self.llm.bind_tools(self.tools)

        # Rolling conversation history (last 20 messages = ~10 turns)
        self.chat_history: list = []

    async def chat(self, user_input: str) -> str:
        """Process one user message and return the agent's response."""

        # Build full message list: system + history + new user message
        messages = (
            [SystemMessage(content=SYSTEM_PROMPT)]
            + self.chat_history
            + [HumanMessage(content=user_input)]
        )

        # Initial LLM call
        response = await self.llm_with_tools.ainvoke(messages)

        # Tool call loop (max 3 rounds — prevents runaway)
        for _ in range(3):
            if not response.tool_calls:
                break

            # Append assistant turn (with tool_use blocks)
            messages.append(response)

            # Execute each tool and append results
            for tc in response.tool_calls:
                tool_fn = self.tools_by_name.get(tc["name"])
                if tool_fn:
                    result = tool_fn.invoke(tc["args"])
                    messages.append(
                        ToolMessage(content=str(result), tool_call_id=tc["id"])
                    )

            # Follow-up LLM call with tool results
            response = await self.llm_with_tools.ainvoke(messages)

        # Extract text content (handles both str and list-of-blocks formats)
        if isinstance(response.content, str):
            output = response.content
        else:
            output = " ".join(
                block.get("text", "")
                for block in response.content
                if isinstance(block, dict) and block.get("type") == "text"
            )

        # Update rolling history
        self.chat_history.append(HumanMessage(content=user_input))
        self.chat_history.append(AIMessage(content=output))
        if len(self.chat_history) > 20:
            self.chat_history = self.chat_history[-20:]

        return output
