"""agy CLI fallback for exam questions without correctKey."""

import json
import re
import subprocess
from typing import Optional

from idrive.config import ROOT_DIR
from idrive.models import ExamQuestion

# Reuse subprocess env cleanup from parent project pattern
import os

_MALLOC_KEYS = (
    "MallocStackLogging", "MallocStackLoggingNoCompact", "MallocScribble",
    "MallocGuardEdges", "MALLOC_STACK_LOGGING",
)


def _subprocess_env() -> dict[str, str]:
    env = os.environ.copy()
    for key in _MALLOC_KEYS:
        env.pop(key, None)
    return env


def _clean_json_text(text: str) -> str:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.MULTILINE)
    text = re.sub(r"```\s*$", "", text, flags=re.MULTILINE)
    return text.strip()


def build_exam_prompt(questions: list[ExamQuestion]) -> str:
    blocks = []
    for i, q in enumerate(questions, 1):
        opts = "\n".join(f"  - {c.key}: {c.value}" for c in q.choices)
        blocks.append(f"Question {i} (id={q.id}):\n{q.text}\nOptions:\n{opts}")
    body = "\n\n".join(blocks)
    return (
        "You are answering a driving safety course exam. "
        "Return ONLY valid JSON, no markdown, no explanation.\n"
        "Format exactly:\n"
        '{"answers":[{"question_id":"<id>","answer_key":"<v2.key>"}]}\n\n'
        f"{body}"
    )


def parse_exam_response(text: str) -> dict[str, str]:
    cleaned = _clean_json_text(text)
    data = json.loads(cleaned)
    answers = data.get("answers", data)
    if not isinstance(answers, list):
        raise ValueError("LLM response missing answers list")
    out: dict[str, str] = {}
    for item in answers:
        qid = item.get("question_id") or item.get("id")
        key = item.get("answer_key") or item.get("key")
        if qid and key:
            out[str(qid)] = str(key)
    return out


def call_agy_for_exam(questions: list[ExamQuestion], logger) -> dict[str, str]:
    need = [q for q in questions if not q.correct_key]
    if not need:
        return {}
    prompt = build_exam_prompt(need)
    logger.info(f"   LLM: asking agy for {len(need)} question(s) without API correctKey")
    try:
        result = subprocess.run(
            ["agy", "-p", prompt, "--model", "Gemini 3.6 Flash (Low)"],
            capture_output=True,
            text=True,
            timeout=90,
            cwd=ROOT_DIR,
            env=_subprocess_env(),
        )
        if result.returncode != 0:
            logger.warning(f"   agy failed: {(result.stderr or result.stdout)[:200]}")
            return {}
        mapping = parse_exam_response(result.stdout)
        logger.info(f"   LLM: parsed {len(mapping)} answer key(s)")
        return mapping
    except FileNotFoundError:
        logger.warning("   agy not found in PATH")
        return {}
    except (json.JSONDecodeError, ValueError, subprocess.TimeoutExpired) as e:
        logger.warning(f"   LLM parse error: {e}")
        return {}


def resolve_answer_key(
    question: ExamQuestion, llm_keys: dict[str, str], logger
) -> Optional[str]:
    if question.correct_key:
        return question.correct_key
    if question.id in llm_keys:
        return llm_keys[question.id]
    logger.error(f"   No answer for question {question.id}: {question.text[:80]}…")
    return None


def label_for_key(question: ExamQuestion, answer_key: str) -> Optional[str]:
    for c in question.choices:
        if c.key == answer_key:
            return c.value
    return None
