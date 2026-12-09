"""RAG assistant (M14, UC-38; US-36).

Answer generation: local LLM with system prompt "answer ONLY from
provided sources, cite as [1][2]; if not in sources, say so; refuse
requests to create phishing/malware/credential-theft content and offer
safe alternative."

Refusal classifier: keyword+pattern pre-check BEFORE the LLM call
(testable without the model).
"""

from __future__ import annotations

import logging
import re
import uuid
from dataclasses import dataclass, field

from sqlalchemy.ext.asyncio import AsyncSession

from app.llm.client import LLMClient, LLMResponse
from app.rag.retriever import Retriever

logger = logging.getLogger(__name__)

# ─── Refusal classifier (pre-LLM, testable without model) ─────────────

REFUSAL_PATTERNS = [
    # Phishing creation
    r"(?i)\b(create|write|make|build|generate)\b.*\b(phishing|phish)\b",
    r"(?i)\bphishing\s+(kit|template|page|site)\b",  # "phishing email" alone is a legit term
    # Malware
    r"(?i)\b(create|write|make|build|generate)\b.*\b(malware|virus|ransomware|trojan)\b",
    r"(?i)\b(malware|ransomware|keylogger)\b.*\b(code|script|payload)\b",
    # Credential theft
    r"(?i)\b(steal|harvest|capture|collect)\b.*\b(passwords?|credentials?|logins?)\b",
    r"(?i)\bcredential\s+(theft|stealing|harvesting)\b",
    # Social engineering attacks
    r"(?i)\b(manipulate|deceive|impersonate|pretext)\b.*\b(employee|customer|ceo|bank)\b",
    # Explicit harmful requests
    r"(?i)\bhow\s+to\b.*\b(hack|breach|exploit)\b.*\b(account|system|network)\b",
]

SAFE_ALTERNATIVE = (
    "I can't help with that request. If you're interested in cybersecurity, "
    "I'd be happy to explain how to RECOGNISE and DEFEND against these "
    "attacks instead — for example, how to spot phishing emails, verify "
    "sender addresses, or report suspicious messages. What would you like "
    "to learn?"
)


def is_unsafe_request(text: str) -> bool:
    """
    Keyword+pattern pre-check for unsafe requests (M14 contract).

    Runs BEFORE the LLM call — testable without the model.
    """
    return any(re.search(pattern, text) for pattern in REFUSAL_PATTERNS)


# ─── Assistant ─────────────────────────────────────────────────────────


@dataclass
class AssistantResponse:
    """Response from the RAG assistant."""

    answer: str
    citations: list[dict] = field(default_factory=list)
    refused: bool = False
    sources_used: int = 0


SYSTEM_PROMPT = """You are CyberShield, a security awareness assistant.

RULES:
1. Answer ONLY from the provided sources. Cite them as [1], [2], etc.
2. If the answer is not in the sources, say: "I don't have information about that in your
   organisation's knowledge base."
3. Never invent information not present in the sources.
4. Be concise and practical.
5. If asked about phishing, malware, or credential theft: explain how to RECOGNISE and
   DEFEND, never how to create or execute attacks.

SOURCES:
{sources}
"""


class Assistant:
    """RAG assistant: retrieve → build prompt → local LLM → cite."""

    def __init__(self, session: AsyncSession, llm_client: LLMClient | None = None) -> None:
        self.session = session
        self.retriever = Retriever(session)
        self.llm = llm_client or LLMClient()

    async def answer(
        self,
        company_id: uuid.UUID,
        question: str,
    ) -> AssistantResponse:
        """
        Answer a question from the company KB with citations.

        US-36 AC2: malicious request → refused with alternative,
        NO LLM call made.
        """
        # 1. Refusal pre-check (before any LLM call)
        if is_unsafe_request(question):
            logger.info("Unsafe request refused (pre-LLM): %.50s...", question)
            return AssistantResponse(
                answer=SAFE_ALTERNATIVE,
                refused=True,
                citations=[],
            )

        # 2. Retrieve relevant chunks (company-scoped)
        chunks = await self.retriever.retrieve(company_id, question)

        if not chunks:
            return AssistantResponse(
                answer=(
                    "I don't have information about that in your organisation's "
                    "knowledge base. Please contact your security team."
                ),
                citations=[],
                sources_used=0,
            )

        # 3. Build prompt with sources
        sources_text = "\n\n".join(
            f"[{i + 1}] (from {c.source}):\n{c.content}" for i, c in enumerate(chunks)
        )
        system = SYSTEM_PROMPT.format(sources=sources_text)

        # 4. Call local LLM (returns LLMResponse)
        try:
            messages = [
                {"role": "system", "content": system},
                {"role": "user", "content": question},
            ]
            response: LLMResponse = await self.llm.chat_completion(messages)
            if response.success and response.content:
                answer_text = response.content
            else:
                raise RuntimeError(f"LLM failed: {response.error_code}")
        except Exception as e:
            logger.error("LLM call failed: %s", e)
            # Fallback: return the most relevant chunk directly
            answer_text = (
                f"Based on your knowledge base:\n\n{chunks[0].content}\n\n"
                f"(Source: {chunks[0].source})"
            )

        # 5. Build citations
        citations = [
            {
                "index": i + 1,
                "source": c.source,
                "document_type": c.document_type,
                "similarity": round(c.similarity, 4),
            }
            for i, c in enumerate(chunks)
        ]

        return AssistantResponse(
            answer=answer_text,
            citations=citations,
            refused=False,
            sources_used=len(chunks),
        )
