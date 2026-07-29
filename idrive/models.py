"""Typed structures for course progress and exams."""

from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class AnswerChoice:
    key: str
    value: str


@dataclass
class ExamQuestion:
    id: str
    text: str
    choices: list[AnswerChoice]
    correct_key: Optional[str] = None
    explanation: Optional[str] = None

    @property
    def correct_label(self) -> Optional[str]:
        if not self.correct_key:
            return None
        for c in self.choices:
            if c.key == self.correct_key:
                return c.value
        return None


@dataclass
class ExamAttempt:
    attempt_id: str
    test_id: str
    progress_id: str
    pseudo_id: str
    mode_type: str
    title: str
    questions: list[ExamQuestion] = field(default_factory=list)
    grade_percent: float = 0.0
    passed: bool = False
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_load(cls, data: dict[str, Any]) -> "ExamAttempt":
        questions = []
        for q in data.get("progressQuestionList", []):
            questions.append(
                ExamQuestion(
                    id=q["_id"],
                    text=q.get("question", ""),
                    choices=[
                        AnswerChoice(key=a["key"], value=a["value"])
                        for a in q.get("answerList", [])
                    ],
                    correct_key=q.get("correctKey"),
                    explanation=q.get("explanation"),
                )
            )
        is_block = data.get("is", {})
        return cls(
            attempt_id=data.get("_id", ""),
            test_id=data.get("testId", ""),
            progress_id=data.get("progressId", ""),
            pseudo_id=data.get("pseudoId", ""),
            mode_type=data.get("modeType", "LEVEL"),
            title=data.get("title", "Exam"),
            questions=questions,
            grade_percent=float(data.get("gradePercent", 0) or 0),
            passed=bool(is_block.get("passed")),
            raw=data,
        )


@dataclass
class CourseNode:
    id: str
    type: str
    link_id: str
    page_idx: int
    educational_seconds: float
    data: dict[str, Any] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_api(cls, raw: dict[str, Any]) -> "CourseNode":
        return cls(
            id=raw.get("_id", ""),
            type=raw.get("type", ""),
            link_id=raw.get("linkId", ""),
            page_idx=int(raw.get("pageIdx", 0)),
            educational_seconds=float(raw.get("educationalSeconds", 0) or 0),
            data=raw.get("data") or {},
            raw=raw,
        )

    @property
    def title(self) -> str:
        return str(self.data.get("title", "") or self.data.get("key", ""))

    @property
    def has_video(self) -> bool:
        return bool(self.data.get("videoUrl") or self.data.get("streamUrl"))

    @property
    def video_seconds(self) -> float:
        return float(self.data.get("videoSeconds", 0) or 0)


@dataclass
class ProgressSnapshot:
    progress_id: str
    course_title: str
    current_level: int
    current_chapter: int
    current_page: int
    current_title: str
    page_count: int
    total_pages: int
    break_end_date: Optional[str] = None
    break_minutes: int = 0
    active_daily_seconds: int = 0
    complete_percent: float = 0.0
    active_seconds_until_break: int = 0
    break_seconds_until_active: int = 0
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def pages_remaining(self) -> int:
        if not self.total_pages:
            return 0
        return max(0, self.total_pages - self.page_count)

    @classmethod
    def from_progress(cls, prog: dict[str, Any], course_title: str = "") -> "ProgressSnapshot":
        course = prog.get("course") or {}
        return cls(
            progress_id=prog.get("_id", ""),
            course_title=course_title or course.get("shortTitle", "") or course.get("title", ""),
            current_level=int(prog.get("currentLevel", 0)),
            current_chapter=int(prog.get("currentChapter", 0)),
            current_page=int(prog.get("currentPage", 0)),
            current_title=prog.get("progressTitleCurrent", ""),
            page_count=int(prog.get("currentPageCount", 0)),
            total_pages=int(prog.get("totalPageCount", 0)),
            break_end_date=prog.get("breakEndDate"),
            break_minutes=int(prog.get("breakMinutes", 0) or 0),
            active_daily_seconds=int(prog.get("activeDailySeconds", 0) or 0),
            complete_percent=float(prog.get("completePercent", 0) or 0),
            active_seconds_until_break=int(
                prog.get("activeSecondsUntilBreak", 0)
                or course.get("activeSecondsUntilBreak", 0)
                or 0
            ),
            break_seconds_until_active=int(prog.get("breakSecondsUntilActive", 0) or 0),
            raw=prog,
        )
