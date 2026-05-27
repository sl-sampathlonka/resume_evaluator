from app.services.evaluator import parse_evaluation_response


def test_parse_includes_evidence_strength():
    raw = """
    {
      "overall_score": 62,
      "metrics": {
        "skills_match": 78,
        "experience_match": 65,
        "education_match": 70,
        "role_fit": 60,
        "evidence_strength": 38
      },
      "recommendation": "maybe",
      "strengths": ["Strong keyword overlap"],
      "gaps": ["JD-tailored skills list without project proof"],
      "summary": "Keywords match but evidence is weak."
    }
    """
    scores = parse_evaluation_response(raw)
    assert scores.metrics.evidence_strength == 38
    assert scores.overall_score == 62
