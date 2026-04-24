"""Utility functions for agents."""

from langchain_groq.chat_models import ChatGroq


def _available_models():
    """
    Top-6 models from groq.
    Fields:
      - id: model id
      - rpm: requests per minute
      - tpm: tokens per minute
      - context: context window in tokens
      - quality_rank: lower is better (1 == best)
    """
    return [
        {
            "id": "openai/gpt-oss-120b",
            "rpm": 30,
            "tpm": 8000,
            "context": 131072,
            "quality_rank": 1,
        },
        {
            "id": "llama-3.3-70b-versatile",
            "rpm": 30,
            "tpm": 12000,
            "context": 131072,
            "quality_rank": 2,
        },
        {
            "id": "deepseek-r1-distill-llama-70b",
            "rpm": 30,
            "tpm": 6000,
            "context": 131072,
            "quality_rank": 3,
        },
        {
            "id": "meta-llama/llama-4-scout-17b-16e-instruct",
            "rpm": 30,
            "tpm": 30000,
            "context": 128000,
            "quality_rank": 4,
        },
        {
            "id": "qwen/qwen3-32b",
            "rpm": 60,
            "tpm": 6000,
            "context": 32768,
            "quality_rank": 5,
        },
        {
            "id": "meta-llama/llama-4-maverick-17b-128e-instruct",
            "rpm": 30,
            "tpm": 6000,
            "context": 131072,
            "quality_rank": 6,
        },
    ]
