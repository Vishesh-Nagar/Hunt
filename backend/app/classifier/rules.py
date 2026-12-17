import re
from dataclasses import dataclass

from app.models import Bucket


@dataclass
class RuleResult:
    bucket: Bucket
    role_tags: list[str]
    reason: str
    needs_llm: bool = False


ROLE_PATTERNS: dict[str, re.Pattern[str]] = {
    "SDE": re.compile(r"\b(sde|software\s+development\s+engineer)\b", re.I),
    "SE": re.compile(r"\b(software\s+engineer|swe)\b", re.I),
    "AI Eng": re.compile(r"\b(ai\s+engineer|ml\s+engineer|machine\s+learning|genai|llm|applied\s+ai)\b", re.I),
    "Backend": re.compile(r"\b(back[\s-]?end|server[\s-]?side|distributed\s+systems|platform\s+engineer)\b", re.I),
    "Frontend": re.compile(r"\b(front[\s-]?end|ui\s+engineer|react|next\.?js)\b", re.I),
    "Fullstack": re.compile(r"\b(full[\s-]?stack)\b", re.I),
    "Java Backend": re.compile(r"\b(java|spring\s*boot|jvm)\b", re.I),
}

NON_TECH_EXCLUSIONS = re.compile(
    r"\b(recruiter|recruiting|talent\s+acquisition|human\s+resources|hrbp|sales|account\s+executive|"
    r"marketing|legal|counsel|finance|accountant|payroll|office\s+manager|executive\s+assistant|"
    r"customer\s+support|operations\s+manager|supply\s+chain)\b",
    re.I,
)

SENIOR_BLOCKERS = re.compile(
    r"\b(staff|principal|distinguished|fellow|director|vp|vice\s+president|head\s+of|"
    r"engineering\s+manager|em\b|architect|senior|sr\.?|lead|iii|l5|l6|l7|sde[\s-]?3|sde[\s-]?iii)\b",
    re.I,
)

YOE_TOO_HIGH = re.compile(r"\b([4-9]|1\d)\s*\+?\s*(?:years|yrs)\b", re.I)

JUNIOR_SIGNALS = re.compile(
    r"\b(entry[\s-]?level|junior|jr\.?|new\s+grad|graduate|associate|intern|internship|"
    r"sde[\s-]?1|sde[\s-]?i\b|swe[\s-]?i\b|l3|l4|0[\s-]*[-–to]+\s*[12]\s*(?:years|yrs)|"
    r"1[\s-]*[-–to]+\s*[23]\s*(?:years|yrs))\b",
    re.I,
)

BORDERLINE_ADJACENT = re.compile(
    r"\b(devops|sre|site\s+reliability|qa|quality\s+assurance|test\s+engineer|sdet|"
    r"data\s+engineer|solutions\s+engineer|developer\s+advocate|support\s+engineer|"
    r"mid[\s-]?level|ii\b|sde[\s-]?2|sde[\s-]?ii)\b",
    re.I,
)


def extract_role_tags(text: str) -> list[str]:
    tags = [tag for tag, pattern in ROLE_PATTERNS.items() if pattern.search(text)]
    if "Java Backend" in tags and "Backend" not in tags:
        tags.append("Backend")
    return tags


def classify_with_rules(title: str, snippet: str = "") -> RuleResult:
    """Fast deterministic pre-filter for Entry/Junior (0-2 YoE) software roles."""
    combined = f"{title} {snippet}"
    tags = extract_role_tags(combined)

    if NON_TECH_EXCLUSIONS.search(title):
        return RuleResult(
            bucket="out_of_range",
            role_tags=tags,
            reason="Non-software role title",
            needs_llm=False,
        )

    if SENIOR_BLOCKERS.search(title) or YOE_TOO_HIGH.search(combined):
        return RuleResult(
            bucket="out_of_range",
            role_tags=tags,
            reason="Seniority or YoE above 0-2 years",
            needs_llm=False,
        )

    has_junior_signal = bool(JUNIOR_SIGNALS.search(combined))

    if tags and has_junior_signal:
        return RuleResult(
            bucket="relevant",
            role_tags=tags,
            reason="Matches target software role + 0-2 YoE / entry signal",
            needs_llm=False,
        )

    if tags and not has_junior_signal:
        # Generic software title without explicit level -> let LLM decide if available
        return RuleResult(
            bucket="on_the_border",
            role_tags=tags,
            reason="Matches target role; seniority/YoE unspecified",
            needs_llm=True,
        )

    if BORDERLINE_ADJACENT.search(title):
        return RuleResult(
            bucket="on_the_border",
            role_tags=tags,
            reason="Adjacent engineering role; review fit",
            needs_llm=True,
        )

    if "engineer" in title.lower() or "developer" in title.lower():
        return RuleResult(
            bucket="on_the_border",
            role_tags=tags,
            reason="Engineering title; needs role/YoE check",
            needs_llm=True,
        )

    return RuleResult(
        bucket="out_of_range",
        role_tags=tags,
        reason="Outside target software roles",
        needs_llm=False,
    )
