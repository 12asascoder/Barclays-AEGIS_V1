"""OpenAI access through LangChain."""
from langchain_openai import ChatOpenAI

from ..core.config import settings

SYSTEM_PROMPT = """You are an expert AML compliance analyst writing Suspicious Activity Reports (SARs).
Write a professional narrative with these sections: Subject, Summary of suspicious activity,
Transaction evidence, Timeline, Basis for suspicion, Recommendation.
Use only the facts provided. Never invent names, amounts, dates or transactions; if something
is missing, say so. Cite transaction IDs exactly as given."""


class LLMError(RuntimeError):
    pass


def generate(prompt: str) -> dict:
    try:
        llm = ChatOpenAI(model=settings.OPENAI_MODEL, api_key=settings.OPENAI_API_KEY, temperature=0.2, timeout=60)
        reply = llm.invoke([("system", SYSTEM_PROMPT), ("human", prompt)])
    except Exception as e:
        raise LLMError(f"The language model request failed ({type(e).__name__}). No report was saved.") from e
    if not reply.content:
        raise LLMError("The language model returned an empty reply. No report was saved.")
    return {"text": reply.content, "model": settings.OPENAI_MODEL, "tokens": (reply.usage_metadata or {}).get("total_tokens", 0)}
