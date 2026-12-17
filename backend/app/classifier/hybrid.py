import json
import logging
from typing import Iterable

from google import genai
from google.genai import types

from app.classifier.rules import RuleResult, classify_with_rules
from app.config import settings
from app.models import Bucket

logger = logging.getLogger(__name__)

VALID_BUCKETS: set[str] = {"relevant", "on_the_border", "out_of_range"}


def _build_prompt(items: list[dict]) -> str:
    return (
        "You are classifying job openings for a candidate targeting Entry / Junior (0-2 YoE) "
        "software roles: SDE, SE, AI Engineer, Backend, Frontend, Fullstack, Java Backend.\n"
        "Classify each job into exactly one bucket:\n"
        "- relevant: strong fit for 0-2 YoE in one of the target software roles.\n"
        "- on_the_border: unclear seniority, adjacent role (e.g. Data/DevOps/SDET/Solutions), or 2-3 YoE.\n"
        "- out_of_range: 4+ YoE, senior/staff/manager, or non-software role.\n\n"
        "Return a JSON array of objects with keys: index (int), bucket (string), reason (short <=12 words).\n\n"
        f"Jobs:\n{json.dumps(items, ensure_ascii=False)}"
    )


def classify_batch_hybrid(jobs: Iterable[dict]) -> list[RuleResult]:
    """Run fast rules first, then use Gemini only for borderline/ambiguous jobs."""
    job_list = list(jobs)
    results = [classify_with_rules(j["title"], j.get("snippet", "")) for j in job_list]

    borderline_indices = [i for i, r in enumerate(results) if r.needs_llm]
    if not borderline_indices or not settings.gemini_api_key or settings.gemini_api_key == "your_gemini_api_key_here":
        return results

    try:
        client = genai.Client(api_key=settings.gemini_api_key)
        batch_size = 20
        for start in range(0, len(borderline_indices), batch_size):
            chunk_idx = borderline_indices[start : start + batch_size]
            payload = [
                {
                    "index": idx,
                    "title": job_list[idx]["title"],
                    "snippet": (job_list[idx].get("snippet") or "")[:300],
                }
                for idx in chunk_idx
            ]
            response = client.models.generate_content(
                model=settings.gemini_model,
                contents=_build_prompt(payload),
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.1,
                ),
            )
            parsed = json.loads(response.text or "[]")
            if isinstance(parsed, list):
                for item in parsed:
                    idx = item.get("index")
                    bucket = item.get("bucket")
                    reason = (item.get("reason") or "").strip()
                    if isinstance(idx, int) and 0 <= idx < len(results) and bucket in VALID_BUCKETS:
                        typed_bucket: Bucket = bucket
                        results[idx] = RuleResult(
                            bucket=typed_bucket,
                            role_tags=results[idx].role_tags,
                            reason=reason or results[idx].reason,
                            needs_llm=False,
                        )
    except Exception as exc:
        logger.warning("Gemini hybrid classification fallback to rules: %s", exc)

    return results
