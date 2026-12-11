"""Policy text in, draft rows out: file reading and the one LLM call (design doc A8)."""


def get_extractor():
    """FastAPI dependency: the LLM extractor, or None when none is configured (drafts then open empty)."""
    return None  # T014: OpenAI-backed extractor when OPENAI_API_KEY is set
