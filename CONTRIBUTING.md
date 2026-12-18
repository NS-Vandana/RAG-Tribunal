# Contributing to RAG-Verdict

    python -m venv .venv
    .\.venv\Scripts\Activate.ps1
    pip install -e ".[dev]"
    ruff check rag_verdict tests
    pytest -v