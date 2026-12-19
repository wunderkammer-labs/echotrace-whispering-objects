import logging
import re
from collections import OrderedDict
from contextlib import closing
from dataclasses import dataclass, replace
from pathlib import Path
from threading import Lock, Thread

from hub.db.store import connect
from hub.services import retirement
from hub.services.time import Moment

logger = logging.getLogger(__name__)
RECENT_RESULTS = 16


@dataclass(frozen=True)
class Request:
    db_path: Path
    story_id: str
    story_revision: int | None
    name: str
    operation: str
    actor_id: str


@dataclass(frozen=True)
class Job:
    request: Request
    retired_name: str = ""
    error: str = ""

    @property
    def pending(self) -> bool:
        return not (self.retired_name or self.error)


class RetirementJobs:
    def __init__(self) -> None:
        self._lock = Lock()
        self._jobs: OrderedDict[str, Job] = OrderedDict()

    def start(self, confirmation: Request, now: Moment) -> None:
        if not re.fullmatch(r"[A-Za-z0-9-]{1,80}", confirmation.operation):
            raise retirement.RetirementError(retirement.STORY_CHANGED)
        with self._lock:
            existing = self._jobs.get(confirmation.operation)
            if existing is not None:
                if existing.request != confirmation:
                    raise retirement.RetirementError(retirement.STORY_CHANGED)
                return
            if any(job.pending for job in self._jobs.values()):
                raise retirement.RetirementError(retirement.REPORT_FAILED)
            if len(self._jobs) >= RECENT_RESULTS:
                self._jobs.popitem(last=False)
            job = Job(confirmation)
            self._jobs[confirmation.operation] = job
            Thread(target=self._run, args=(job, now), name="story-retirement", daemon=True).start()

    def lookup(self, operation: str, actor_id: str) -> Job | None:
        with self._lock:
            job = self._jobs.get(operation)
            return job if job and job.request.actor_id == actor_id else None

    def _run(self, job: Job, now: Moment) -> None:
        confirmation = job.request
        try:
            with closing(connect(confirmation.db_path)) as db:
                retired_name = retirement.retire(
                    db,
                    db_path=confirmation.db_path,
                    assets_root=confirmation.db_path.parent / "assets",
                    story_id=confirmation.story_id,
                    story_revision=confirmation.story_revision,
                    name=confirmation.name,
                    operation=confirmation.operation,
                    actor_id=confirmation.actor_id,
                    now=now,
                )
            completed = replace(job, retired_name=retired_name)
        except retirement.RetirementError as error:
            completed = replace(job, error=str(error))
        except Exception:
            logger.exception("Story retirement failed")
            completed = replace(job, error=retirement.REPORT_FAILED)
        with self._lock:
            self._jobs[confirmation.operation] = completed
