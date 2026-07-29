"""REST client for prd.xgritapi.com using Playwright request context."""

import json
from typing import Any, Optional

from playwright.async_api import APIRequestContext, APIResponse

from idrive.config import API_BASE, APP_BASIC_AUTH, BRAND_ID, BUILD_NUM
from idrive.models import CourseNode, ExamAttempt, ProgressSnapshot


class IdriveApiError(Exception):
    def __init__(self, message: str, status: int = 0, body: Any = None):
        super().__init__(message)
        self.status = status
        self.body = body


class IdriveClient:
    def __init__(self, request: APIRequestContext, session_token: str):
        self._request = request
        self._session = session_token

    def _headers(self, extra: Optional[dict[str, str]] = None) -> dict[str, str]:
        h = {
            "authorization": APP_BASIC_AUTH,
            "x-aceable-session": self._session,
            "x-aceable-brandid": BRAND_ID,
            "x-aceable-platform": "WEB",
            "x-aceable-buildnum": BUILD_NUM,
            "accept": "application/json",
            "content-type": "application/json",
        }
        if extra:
            h.update(extra)
        return h

    async def _parse(self, resp: APIResponse) -> Any:
        text = await resp.text()
        if resp.status >= 400:
            try:
                body = json.loads(text)
            except json.JSONDecodeError:
                body = text
            raise IdriveApiError(f"API {resp.status}: {text[:300]}", resp.status, body)
        if not text:
            return None
        return json.loads(text)

    async def get_progress(self, progress_id: str) -> dict[str, Any]:
        return await self._parse(
            await self._request.get(f"{API_BASE}progress/{progress_id}", headers=self._headers())
        )

    async def courseflow_start(self, progress_id: str) -> dict[str, Any]:
        return await self._parse(
            await self._request.get(
                f"{API_BASE}courseflow/start?progressId={progress_id}",
                headers=self._headers(),
            )
        )

    async def courseflow_advance(
        self,
        progress_id: str,
        chapter_cache_key: str,
        current_node_id: str,
        node_type: str,
        *,
        is_passed: bool = True,
        is_active: bool = True,
    ) -> dict[str, Any]:
        """Advance to the next courseflow node (mirrors UI Next button)."""
        payload = {
            "progressId": progress_id,
            "chapterCacheKey": chapter_cache_key,
            "currentNodeId": current_node_id,
            "isActive": is_active,
            "isPassed": is_passed,
            "nodeType": node_type,
        }
        return await self._parse(
            await self._request.post(
                f"{API_BASE}courseflow/advance",
                headers=self._headers(),
                data=json.dumps(payload),
            )
        )

    async def courseflow_video_pause(
        self,
        progress_id: str,
        current_node_id: str,
        current_video_seconds: float,
    ) -> dict[str, Any]:
        payload = {
            "progressId": progress_id,
            "currentNodeId": current_node_id,
            "currentVideoSeconds": current_video_seconds,
        }
        return await self._parse(
            await self._request.post(
                f"{API_BASE}courseflow/videopause",
                headers=self._headers(),
                data=json.dumps(payload),
            )
        )

    async def test_summary(
        self, progress_id: str, mode_type: str, pseudo_id: str
    ) -> dict[str, Any]:
        return await self._parse(
            await self._request.get(
                f"{API_BASE}progress-test/summary?progressId={progress_id}"
                f"&modeType={mode_type}&pseudoId={pseudo_id}",
                headers=self._headers(),
            )
        )

    async def test_load(
        self, progress_id: str, mode_type: str, pseudo_id: str
    ) -> ExamAttempt:
        data = await self._parse(
            await self._request.get(
                f"{API_BASE}progress-test/load?progressId={progress_id}"
                f"&modeType={mode_type}&pseudoId={pseudo_id}",
                headers=self._headers(),
            )
        )
        return ExamAttempt.from_load(data)

    async def submit_exam(self, attempt_id: str, answer_list: list[dict[str, str]]) -> ExamAttempt:
        """POST progress-test/{attemptId} with {answerList: [{questionId, answerKey}, ...]}."""
        data = await self._parse(
            await self._request.post(
                f"{API_BASE}progress-test/{attempt_id}",
                headers=self._headers(),
                data=json.dumps({"answerList": answer_list}),
            )
        )
        return ExamAttempt.from_load(data)

    def parse_courseflow_nodes(self, data: dict[str, Any]) -> list[CourseNode]:
        return [CourseNode.from_api(n) for n in data.get("nodeList", [])]

    async def progress_snapshot(self, progress_id: str) -> ProgressSnapshot:
        prog = await self.get_progress(progress_id)
        course = prog.get("course") or {}
        title = course.get("title") or course.get("shortTitle") or ""
        snap = ProgressSnapshot.from_progress(prog, title)
        if prog.get("currentPageCount") and prog.get("totalPageCount"):
            snap.page_count = int(prog["currentPageCount"])
            snap.total_pages = int(prog["totalPageCount"])
            if snap.total_pages:
                snap.complete_percent = 100.0 * snap.page_count / snap.total_pages
        return snap
