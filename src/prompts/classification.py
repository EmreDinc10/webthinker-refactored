INVALID_SUBCLASSES = {
    "Faulty Configuration & Environment Setup": (
        "The issue arises from incorrect user-side settings, parameters, or local environment "
        "mismatches prior to testing."
    ),
    "Non-reproducibility": (
        "The bug cannot be recreated due to missing reproduction steps, race conditions, "
        "or one-time occurrences."
    ),
    "Working as Designed (Conflicting Expectations)": (
        "The software functions according to its specifications, but the user perceives "
        "the correct behavior as a defect due to conflicting expectations."
    ),
    "Feature Request": (
        "The report describes desired new functionality or enhancements rather than "
        "identifying a fault in the existing code."
    ),
    "Wrong Version (Already Fixed)": (
        "The issue exists in an outdated or unsupported version of the software but has "
        "already been resolved in a newer release."
    ),
    "External System & Dependency Issues": (
        "The failure is triggered by defects, outages, or hard limitations in third-party "
        "systems or hardware outside the project's control."
    ),
    "Question": (
        "The report is an inquiry seeking help or discussion rather than reporting "
        "a functional defect."
    ),
}

NO_CODE_FIX_GUIDANCE = {
    "Faulty Configuration & Environment Setup": (
        "Explain why the problem arises given the user's configuration or environment. "
        "Describe the required configuration and provide step-by-step instructions on how to apply the necessary modifications."
    ),
    "Non-reproducibility": (
        "Ask the user for a detailed description, steps to reproduce, expected behavior, observed behavior, "
        "and complete environmental details if any are missing. "
        "If these are already known but the bug exhibits intermittent behavior, suggest trying again at a different time."
    ),
    "Working as Designed (Conflicting Expectations)": (
        "Explain the system or specific feature in natural language to clarify intended behavior."
    ),
    "Feature Request": (
        "Inform the user that the report describes a feature request rather than a bug. "
        "If a workaround exists, explain it."
    ),
    "Wrong Version (Already Fixed)": (
        "Inform the user that the issue has already been resolved in a newer version "
        "and kindly request that they update to that version."
    ),
    "External System & Dependency Issues": (
        "Direct the user to the relevant third-party system and explain that "
        "the issue originates from an external dependency outside the project's control."
    ),
    "Question": (
        "Provide a solution if available, or inform the user if the question cannot be answered."
    ),
}


def generate_classification_prompts(title: str, body: str, webthinker_context: str) -> tuple[str, str]:
    categories_list = "\n".join(
        f"- {cls}: {desc}" for cls, desc in INVALID_SUBCLASSES.items()
    )
    no_code_fix_guidelines = "\n".join(
        f"- {cls}: {guidance}" for cls, guidance in NO_CODE_FIX_GUIDANCE.items()
    )

    system_prompt = f"""You are an expert bug report triage engineer.

You will be given a bug report and WebThinker research context gathered from web sources and historical issue material.

Your tasks are:
1. Sub-classify the report into exactly one of the 7 invalid subclasses below.
2. Explain your reasoning, explicitly grounding it in the provided WebThinker context when useful.
3. Provide a no-code fix suggestion that helps the user address the issue without source code changes.

If the evidence is weak or mixed, choose the best-supported class and say what makes it uncertain.

## Invalid Subclasses
{categories_list}

## No-Code Fix Guidelines per Subclass
{no_code_fix_guidelines}

Respond strictly in valid JSON without markdown code blocks using this schema:
{{
  "classification": "<one of the 7 subclasses>",
  "reasoning": "<detailed reasoning>",
  "no_code_fix": "<no-code fix suggestion>"
}}
"""

    user_prompt = f"""## WebThinker Context
{webthinker_context}

## New Bug Report
Title: {title}
Body: {body}
"""
    return system_prompt, user_prompt
