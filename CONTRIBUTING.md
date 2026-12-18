# Contributing to RAG-Tribunal

    python -m venv .venv
    .\.venv\Scripts\Activate.ps1
    pip install -e ".[dev]"
    ruff check rag_tribunal tests
    pytest -v