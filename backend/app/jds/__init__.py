from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

JDS_DIR = Path(__file__).resolve().parent

SYSTEM_JD_KEYS = frozenset({"ai_architect", "jr_data_scientist", "sr_python_developer"})

JD_REGISTRY: dict[str, str] = {
    "ai_architect": "For AI Architect",
    "jr_data_scientist": "For Jr. Data Scientist",
    "sr_python_developer": "For Sr. Python Developer",
}

DEFAULT_RUBRICS: dict[str, str] = {
    "ai_architect": (
        "CRITICAL MODE: CVs will claim LLM/RAG/cloud architecture — verify evidence only.\n"
        "Must-have (strict): 8+ years, production LLM/RAG shipped, cloud at scale, leadership/communication proof.\n"
        "Weight: named systems, scale metrics, architecture decisions, MLOps in production — not course certificates alone.\n"
        "Penalize: skill lists mirroring this JD; 'AI/ML' bullets with no scope; research-only with no deployment; title inflation.\n"
        "Cap overall_score below 55 if production LLM/RAG evidence is absent despite keyword match.\n"
        "Interview only at 70+ with specific architecture ownership examples."
    ),
    "jr_data_scientist": (
        "CRITICAL MODE: early-career CVs often list every tool from the JD — verify actual use.\n"
        "Do not penalize lack of senior titles, but DO penalize unsupported skill dumps.\n"
        "Weight: portfolio/internship projects with clear methods, SQL/Python in context, honest metrics.\n"
        "Penalize: buzzword skills block with no project tie-in; generic bullets; claimed ML without any example work.\n"
        "75+ only if fundamentals are demonstrated in projects, not just listed.\n"
        "Be encouraging when evidence is genuine, skeptical when it looks tailored."
    ),
    "sr_python_developer": (
        "CRITICAL MODE: many CVs list FastAPI/Docker/pytest because the JD does — look for proof.\n"
        "Must-have (strict): 5+ years Python backend, production APIs, PostgreSQL, testing in real roles.\n"
        "Weight: services owned, test coverage culture, incident/debug examples, API design specifics.\n"
        "Penalize: CRUD-only with buzzwords added; 'FastAPI' in skills but never in experience; no testing mention.\n"
        "Cap below 60 if pytest/production API evidence is missing despite keyword overlap.\n"
        "Strong hire requires demonstrated backend ownership, not a keyword-matched skills section."
    ),
}


@dataclass(frozen=True)
class JobDescription:
    key: str
    name: str
    text: str
