import json
import uuid
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Dict, Any, Optional

from database import db_cursor


class BackgroundJobManager:
    """ThreadPool-backed async job runner with MySQL state persistence & duplicate prevention."""

    def __init__(self, max_workers: int = 2):
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="eval_worker")
        self._lock = threading.Lock()
        self._active_sheets: Dict[int, str] = {}

    def submit_sheet_job(
        self,
        answer_sheet_id: int,
        job_type: str,
        user_id: int,
        worker_fn: Callable[[int, str, Callable[[int, str], None]], Dict[str, Any]],
    ) -> Dict[str, Any]:
        with self._lock:
            existing_uuid = self._active_sheets.get(answer_sheet_id)
            if existing_uuid:
                return {"job_uuid": existing_uuid, "status": "AlreadyRunning", "deduplicated": True}

            # Check DB for an active job too
            try:
                with db_cursor() as (conn, cur):
                    cur.execute(
                        """
                        SELECT job_uuid, status
                        FROM evaluation_jobs
                        WHERE answer_sheet_id = %s
                          AND status IN ('Queued', 'Processing')
                        ORDER BY id DESC LIMIT 1
                        """,
                        (answer_sheet_id,),
                    )
                    row = cur.fetchone()
                    if row:
                        self._active_sheets[answer_sheet_id] = row["job_uuid"]
                        return {"job_uuid": row["job_uuid"], "status": row["status"], "deduplicated": True}
            except Exception:
                pass

            job_uuid = uuid.uuid4().hex
            with db_cursor(commit=True) as (conn, cur):
                cur.execute(
                    """
                    INSERT INTO evaluation_jobs
                    (job_uuid, answer_sheet_id, job_type, status, progress_percent, current_step, created_by)
                    VALUES (%s, %s, %s, 'Queued', 0, 'Queued for processing', %s)
                    """,
                    (job_uuid, answer_sheet_id, job_type, user_id),
                )
            self._active_sheets[answer_sheet_id] = job_uuid

        def _update_progress(pct: int, step: str):
            try:
                with db_cursor(commit=True) as (conn, cur):
                    cur.execute(
                        """
                        UPDATE evaluation_jobs
                        SET status = 'Processing',
                            progress_percent = %s,
                            current_step = %s
                        WHERE job_uuid = %s
                        """,
                        (max(0, min(100, int(pct))), step[:250], job_uuid),
                    )
            except Exception:
                pass

        def _runner():
            try:
                _update_progress(5, "Starting background evaluation pipeline")
                result = worker_fn(answer_sheet_id, job_uuid, _update_progress)
                with db_cursor(commit=True) as (conn, cur):
                    cur.execute(
                        """
                        UPDATE evaluation_jobs
                        SET status = 'Completed',
                            progress_percent = 100,
                            current_step = 'Completed',
                            result_json = %s
                        WHERE job_uuid = %s
                        """,
                        (json.dumps(result, default=str), job_uuid),
                    )
            except Exception as exc:
                try:
                    with db_cursor(commit=True) as (conn, cur):
                        cur.execute(
                            """
                            UPDATE evaluation_jobs
                            SET status = 'Failed',
                                current_step = 'Failed',
                                error_message = %s
                            WHERE job_uuid = %s
                            """,
                            (str(exc), job_uuid),
                        )
                except Exception:
                    pass
            finally:
                with self._lock:
                    if self._active_sheets.get(answer_sheet_id) == job_uuid:
                        self._active_sheets.pop(answer_sheet_id, None)

        self._executor.submit(_runner)
        return {"job_uuid": job_uuid, "status": "Queued", "deduplicated": False}

    def get_job(self, job_uuid: str) -> Optional[Dict[str, Any]]:
        with db_cursor() as (conn, cur):
            cur.execute(
                """
                SELECT job_uuid, answer_sheet_id, job_type, status,
                       progress_percent, current_step, result_json,
                       error_message, created_at, updated_at
                FROM evaluation_jobs
                WHERE job_uuid = %s
                LIMIT 1
                """,
                (job_uuid,),
            )
            row = cur.fetchone()
        if not row:
            return None
        if row.get("result_json"):
            try:
                row["result"] = json.loads(row["result_json"])
            except Exception:
                row["result"] = None
        else:
            row["result"] = None
        row.pop("result_json", None)
        if row.get("created_at"):
            row["created_at"] = row["created_at"].isoformat()
        if row.get("updated_at"):
            row["updated_at"] = row["updated_at"].isoformat()
        return row


job_manager = BackgroundJobManager(max_workers=2)
