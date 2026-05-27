from __future__ import annotations

import json
import logging
import re

from pydantic import ValidationError

from app.schemas import EvaluationScores

logger = logging.getLogger(__name__)

EVAL_SYSTEM = (
    "You are a skeptical, experienced technical recruiter conducting critical CV screening. "
    "Candidates often tailor CVs to mirror JD keywords — your job is to separate genuine fit from "
    "surface alignment. Demand evidence: projects, outcomes, timelines, scope, and depth. "
    "Do not reward keyword overlap alone. Return ONLY valid JSON matching the required schema."
)

CRITICAL_EVAL_PRINCIPLES = """
## Critical evaluation principles (apply strictly)

Most CVs are written to match the JD language. Do NOT score high based on keyword overlap alone.

1. **Evidence over claims**
   - Score skills only when backed by concrete examples (projects, employers, tools used in context).
   - Treat unsupported skill lists, buzzwords, and JD-mirrored phrasing as weak evidence unless proven elsewhere in the CV.

2. **Depth vs padding**
   - Distinguish "mentioned" from "demonstrated": e.g. "Led RAG pipeline serving 50k queries/day" vs "RAG, LLM, AI".
   - Penalize generic bullets that could apply to any role or read like they were copied from the JD.

3. **Consistency checks**
   - Cross-check seniority: job titles, years of experience, and scope of responsibilities must align.
   - Flag timeline gaps, title inflation, or sudden keyword clustering without supporting history.

4. **Must-have vs nice-to-have**
   - Apply the JD's must-have requirements strictly. Missing must-haves should cap overall_score regardless of keyword match.
   - Nice-to-haves should not compensate for missing core requirements.

5. **Outcome orientation**
   - Prefer measurable impact (metrics, scale, delivery, cost, latency, revenue, users) over responsibility lists.
   - Low scores when bullets are vague ("worked on AI initiatives") with no specifics.

6. **Red flags to call out in gaps**
   - Keyword stuffing matching the JD without depth
   - Skills listed but never used in any role description
   - Overclaimed seniority relative to tenure
   - No evidence for must-have tools or domains

7. **Scoring discipline**
   - evidence_strength reflects proof quality independent of keyword overlap — score it strictly
   - 85–100: strong, evidenced fit with clear must-haves and relevant outcomes
   - 70–84: good fit with minor gaps; most must-haves evidenced
   - 50–69: partial fit; keyword overlap but missing depth or key requirements
   - Below 50: poor fit or largely unsupported claims
   - If skills_match is high but evidence_strength is below 45, note JD-tailoring in gaps and cap overall_score

Be fair but critical. When uncertain, score lower and explain why in gaps.
"""

JSON_SCHEMA_HINT = """
Return JSON with this exact structure:
{
  "overall_score": <0-100 integer>,
  "metrics": {
    "skills_match": <0-100>,
    "experience_match": <0-100>,
    "education_match": <0-100>,
    "role_fit": <0-100>,
    "evidence_strength": <0-100>
  },
  "recommendation": "<one of: strong_hire, interview, maybe, reject>",
  "strengths": ["...", "..."],
  "gaps": ["...", "..."],
  "summary": "<2-4 sentence narrative>"
}

evidence_strength measures how well CV claims are substantiated (projects, metrics, role context) vs
unsupported keywords, buzzword lists, or obvious JD mirroring. Low evidence_strength should pull
overall_score down even when skills_match looks high.
"""


def merge_evaluation_instructions(
    jd_rubric: str | None,
    batch_instructions: str | None,
) -> str | None:
    parts: list[str] = []
    if jd_rubric and jd_rubric.strip():
        parts.append(jd_rubric.strip())
    if batch_instructions and batch_instructions.strip():
        parts.append(batch_instructions.strip())
    return "\n\n".join(parts) if parts else None


def build_evaluation_prompt(
    cv_text: str,
    jd_text: str,
    custom_instructions: str | None,
) -> str:
    parts = [
        "## Job Description",
        jd_text.strip(),
        "",
        "## Candidate CV (extracted text)",
        cv_text.strip() or "(No text extracted — use attached images if provided.)",
        "",
        CRITICAL_EVAL_PRINCIPLES,
        "",
        "## Metric definitions (score 0–100 each; require evidence, not keywords alone)",
        "- evidence_strength: substantiation quality — are skills/requirements proven in role bullets with outcomes, or only listed/mirrored from the JD? (LOW = likely tailoring)",
        "- skills_match: demonstrated technical/domain skills with contextual proof — not skill-list overlap with the JD",
        "- experience_match: relevant roles, tenure, seniority, and scope — penalize title inflation and unrelated years",
        "- education_match: degrees, certifications, and training that credibly support the JD — ignore irrelevant credentials",
        "- role_fit: career trajectory, ownership, and soft signals — penalize generic or JD-copy-paste bullets",
        "- overall_score: holistic evidenced fit; must-haves missing OR evidence_strength below 50 → cap below 60",
        "",
        JSON_SCHEMA_HINT,
    ]
    if custom_instructions and custom_instructions.strip():
        parts.extend(["", "## Role-specific and batch instructions", custom_instructions.strip()])
    return "\n".join(parts)


def _extract_json(raw: str) -> str:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        return text[start : end + 1]
    return text


def parse_evaluation_response(raw: str) -> EvaluationScores:
    cleaned = _extract_json(raw)
    try:
        data = json.loads(cleaned)
        return EvaluationScores.model_validate(data)
    except (json.JSONDecodeError, ValidationError) as exc:
        logger.warning("Failed to parse evaluation JSON: %s raw=%r", exc, raw[:500])
        raise ValueError(f"Model returned invalid evaluation JSON: {exc}") from exc
