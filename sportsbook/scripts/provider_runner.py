from __future__ import annotations

import json
import os
import sys
import threading
import time
import uuid
from lib.iso_time import read_timestamp
from lib.workday_http import source_budget
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence


VALID_STATUSES = {"success", "empty", "error", "timeout", "blocked"}
# A blocked source keeps its stored jobs. The run stays healthy while the last successful read of that source
# is younger than this; older than this (or never read) it is a degradation. Runs are 12 hours apart.
BLOCKED_STALE_HOURS = float(os.environ.get("BLOCKED_STALE_HOURS", "36"))


@dataclass(frozen=True)
class ProviderReceipt:
    provider: str
    status: str
    job_count: int
    duration_ms: int
    error: str | None
    detail_missing: int = 0
    employer_index: bool = False
    confirmed_empty: bool = False
    detail_cached: int = 0
    detail_refresh_deferred: int = 0
    # Only for status "blocked": when this source was last read successfully, and whether that is too old.
    last_verified_at: str | None = None
    blocked_stale: bool = False
    started_at: str | None = None
    finished_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ProviderRun:
    jobs: list[Any]
    receipts: list[ProviderReceipt]


class _ProviderTask:
    def __init__(self, provider: Any, timeout_seconds: float):
        self.provider = provider
        self.name = str(getattr(provider, "company", provider.__class__.__name__))
        self.started_utc = datetime.now(timezone.utc)
        self.started = time.monotonic()
        self.deadline = self.started + timeout_seconds
        self.finished: float | None = None
        self.jobs: list[Any] = []
        self.confirmed_empty = False
        self.error: Exception | None = None
        self.done = threading.Event()
        self.thread = threading.Thread(
            target=self._invoke,
            name=f"provider-{self.name}",
            daemon=True,
        )

    def _invoke(self) -> None:
        try:
            # Absolute deadline starts with the existing task, not the first retry.
            with source_budget(self.deadline - min(5.0, (self.deadline - self.started) / 10)):
                result = self.provider.scrape()
            self.jobs = list(result or [])
            self.confirmed_empty = not self.jobs and getattr(result, "confirmed_empty", False) is True
        except Exception as exc:  # Provider failures become explicit receipts.
            self.error = exc
        finally:
            self.finished = time.monotonic()
            self.done.set()


def _job_field(job: Any, field: str) -> Any:
    if isinstance(job, Mapping):
        return job.get(field)
    return getattr(job, field, None)


def is_valid_job(job: Any) -> bool:
    return all(_job_field(job, field) for field in ("company", "title", "url"))


def _duration_ms(task: _ProviderTask, finished: float) -> int:
    return max(0, int(round((finished - task.started) * 1000)))


def _completed_receipt(
    task: _ProviderTask,
    validator: Callable[[Any], bool],
) -> tuple[list[Any], ProviderReceipt]:
    finished = task.finished or time.monotonic()
    duration_ms = _duration_ms(task, finished)
    if task.error is not None:
        message = f"{type(task.error).__name__}: {task.error}"[:500]
        if getattr(task.error, "source_blocked", False) is True:
            # The site refused the request. Stored jobs are left open; whether this degrades the run is decided
            # from the age of the last successful read (judge_blocked), which is unknown here, so it starts stale.
            return [], ProviderReceipt(task.name, "blocked", 0, duration_ms, message, blocked_stale=True)
        return [], ProviderReceipt(task.name, "error", 0, duration_ms, message)
    if not task.jobs:
        if task.confirmed_empty:
            return [], ProviderReceipt(task.name, "empty", 0, duration_ms, None, confirmed_empty=True)
        # 2026-11-19: this was recorded as "empty" and the run stayed healthy (DraftKings returned nothing at
        # 09:38 UTC with 68 stored open jobs). Nothing is closed for this source; it is reported as failed.
        return [], ProviderReceipt(task.name, "error", 0, duration_ms,
                                   "returned no postings and did not confirm that its board is empty; "
                                   "stored postings are left open")

    invalid_count = sum(1 for job in task.jobs if not validator(job))
    if invalid_count:
        message = f"invalid_job_rows={invalid_count}; provider output rejected"
        return [], ProviderReceipt(task.name, "error", 0, duration_ms, message)
    missing = sum(bool(_job_field(job, "detail_unavailable")) and not _job_field(job, "detail_cached") for job in task.jobs)
    cached = sum(bool(_job_field(job, "detail_cached")) for job in task.jobs)
    deferred = sum(bool(_job_field(job, "detail_refresh_deferred")) for job in task.jobs)
    employer_index = any(_job_field(job, "employer_index") for job in task.jobs)
    return task.jobs, ProviderReceipt(task.name, "success", len(task.jobs), duration_ms, None, missing, employer_index,
                                      detail_cached=cached, detail_refresh_deferred=deferred)


def run_providers(
    providers: Iterable[Any],
    timeout_seconds: float,
    *,
    validator: Callable[[Any], bool] = is_valid_job,
    poll_seconds: float = 0.01,
) -> ProviderRun:
    """Run providers independently without executor shutdown waiting on hung calls."""
    if timeout_seconds <= 0:
        raise ValueError("timeout_seconds must be greater than zero")

    tasks: Sequence[_ProviderTask] = [
        _ProviderTask(provider, timeout_seconds) for provider in providers
    ]
    for task in tasks:
        task.thread.start()

    unresolved = set(range(len(tasks)))
    results: dict[int, tuple[list[Any], ProviderReceipt]] = {}
    while unresolved:
        now = time.monotonic()
        for index in list(unresolved):
            task = tasks[index]
            if task.done.is_set():
                results[index] = _completed_receipt(task, validator)
                unresolved.remove(index)
            elif now >= task.deadline:
                receipt = ProviderReceipt(
                    task.name,
                    "timeout",
                    0,
                    _duration_ms(task, now),
                    f"provider exceeded {timeout_seconds:g}s timeout",
                )
                results[index] = ([], receipt)
                unresolved.remove(index)
        if unresolved:
            next_deadline = min(tasks[index].deadline for index in unresolved)
            time.sleep(max(0.0, min(poll_seconds, next_deadline - time.monotonic())))

    jobs: list[Any] = []
    receipts: list[ProviderReceipt] = []
    for index in range(len(tasks)):
        provider_jobs, receipt = results[index]
        jobs.extend(provider_jobs)
        start = tasks[index].started_utc
        end = start + timedelta(milliseconds=receipt.duration_ms)
        receipts.append(replace(receipt, started_at=start.isoformat(), finished_at=end.isoformat()))
    return ProviderRun(jobs=jobs, receipts=receipts)


def judge_blocked(receipts: Sequence[ProviderReceipt], last_success: Mapping[str, str | None],
                  now: datetime | None = None) -> list[ProviderReceipt]:
    """Give every blocked receipt the time its source was last read and decide whether that is too old.

    last_success maps a provider name to the ISO time of its newest successful read (None or absent: never).
    A blocked source that was read within BLOCKED_STALE_HOURS is not a degradation: its jobs were verified
    recently and stay listed. Older than that, or never read, it is.
    """
    from dataclasses import replace
    moment = now or datetime.now(timezone.utc)
    judged = []
    for receipt in receipts:
        if receipt.status == "blocked":
            seen = last_success.get(receipt.provider)
            hours = None
            if seen:
                try:
                    hours = (moment - read_timestamp(str(seen))).total_seconds() / 3600
                except ValueError:
                    hours = None
            stale = hours is None or hours > BLOCKED_STALE_HOURS
            note = (f"latest refresh blocked; stored jobs kept; last verified {seen} ({hours:.1f} h ago)" if hours is not None
                    else "latest refresh blocked; stored jobs kept; never read successfully")
            receipt = replace(receipt, last_verified_at=seen or None, blocked_stale=stale,
                              error=(note + " | " + (receipt.error or ""))[:500])
        judged.append(receipt)
    return judged


def resolve_manifest_path(explicit=None, *, base_dir=None) -> Path:
    root = Path(base_dir or os.environ.get("ABET_BASE_DIR") or Path(__file__).resolve().parents[1])
    configured = explicit or os.environ.get("ABET_JOBS_MANIFEST_PATH")
    path = Path(configured) if configured else Path("data/runtime/latest_scrape_manifest.json")
    return (path if path.is_absolute() else root / path).resolve()


def write_manifest_atomic(manifest: dict, path=None, *, base_dir=None) -> Path:
    destination = resolve_manifest_path(path, base_dir=base_dir)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(f".{destination.name}.{uuid.uuid4().hex}.tmp")
    try:
        with temporary.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(manifest, handle, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, destination)
    finally:
        if temporary.exists():
            temporary.unlink()
    return destination


def _provider_names(receipts: Sequence[ProviderReceipt], status: str) -> list[str]:
    return [receipt.provider for receipt in receipts if receipt.status == status]


def derive_overall_status(
    receipts: Sequence[ProviderReceipt],
    database_publish_ok: bool,
    discord_notify_ok: bool | None,
    receipt_write_errors=None,
) -> str:
    if not database_publish_ok or not any(r.status == "success" or getattr(r, "confirmed_empty", False) for r in receipts):
        return "failed"
    # 2026-08-12: "empty" is a VALID outcome, not a degradation. A company with no
    # current openings returns zero rows and that is correct — Chalkboard's board is
    # genuinely empty. Counting it as degraded made overall_status permanently
    # degraded, which would have the watchdog crying wolf every 6 hours forever. A
    # status that is always bad is a status nobody reads, and that is precisely how
    # the original 22-day outage went unnoticed.
    #
    # error and timeout mean the scrape did not work and are still degradations.
    # An unexpected empty (a provider that had jobs yesterday and none today) is a
    # real signal, but it is a DELTA question the manifest cannot answer alone —
    # providers_empty is published so the watchdog can reason about it separately.
    # 2026-11-18: a posting whose description text could not be fetched is still a valid posting
    # (title, link, location); it is saved and announced. Workday refuses description requests from
    # cloud runners, so counting it as a degradation kept this status red for three days while every
    # source passed. detail_missing stays in each provider receipt as the record of what is missing.
    degraded = any(receipt.status in ("error", "timeout") for receipt in receipts)
    # 2026-11-19: a source whose site refused the request ("blocked") keeps its stored jobs. It degrades the
    # run only when its last successful read is too old (or it was never read): see judge_blocked.
    degraded = degraded or any(receipt.status == "blocked" and getattr(receipt, "blocked_stale", True) for receipt in receipts)
    degraded = degraded or discord_notify_ok is False or bool(receipt_write_errors)
    return "degraded" if degraded else "healthy"


def build_manifest(
    *,
    run_id: str,
    started_at_utc: str,
    finished_at_utc: str,
    duration_ms: int,
    trigger_source: str,
    providers_expected: list[str],
    provider_run: ProviderRun,
    jobs_published: int,
    database_publish_ok: bool,
    discord_notify_ok: bool | None,
    receipt_write_errors=None,
) -> dict:
    receipts = provider_run.receipts
    return {
        "schema_version": "abet.jobs.scrape-manifest.v1",
        "run_id": run_id,
        "started_at_utc": started_at_utc,
        "finished_at_utc": finished_at_utc,
        "duration_ms": duration_ms,
        "trigger_source": trigger_source,
        "providers_expected": providers_expected,
        "providers_success": _provider_names(receipts, "success"),
        "providers_empty": _provider_names(receipts, "empty"),
        "providers_error": _provider_names(receipts, "error"),
        "providers_timeout": _provider_names(receipts, "timeout"),
        "providers_blocked": _provider_names(receipts, "blocked"),
        "providers_blocked_stale": [r.provider for r in receipts if r.status == "blocked" and getattr(r, "blocked_stale", True)],
        "jobs_collected": len(provider_run.jobs),
        "jobs_published": jobs_published,
        "database_publish_ok": database_publish_ok,
        "discord_notify_ok": discord_notify_ok,
        "overall_status": derive_overall_status(
            receipts,
            database_publish_ok,
            discord_notify_ok,
            receipt_write_errors,
        ),
        "provider_receipts": [receipt.to_dict() for receipt in receipts],
    }


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def execute_pipeline(
    *,
    providers: Sequence[Any],
    trigger_source: str,
    timeout_seconds: float,
    publish_fn: Callable[[list[Any]], Mapping[str, Any]],
    notify_fn: Callable[[list[Any]], bool | None],
    receipt_publish_fn: Callable[[Sequence[ProviderReceipt], str], Sequence[str] | None],
    manifest_path=None,
) -> dict:
    expected = [str(getattr(provider, "company", provider.__class__.__name__)) for provider in providers]
    started_at = _utc_iso()
    started_clock = time.monotonic()
    run_id = os.environ.get("ABET_JOBS_RUN_ID") or uuid.uuid4().hex
    provider_run = run_providers(providers, timeout_seconds)
    for receipt in provider_run.receipts:
        print(
            f"[{receipt.provider}] {receipt.status.upper()}: "
            f"jobs={receipt.job_count} duration_ms={receipt.duration_ms}"
            + (f" error={receipt.error}" if receipt.error else "")
        )

    database_ok, discord_ok, jobs_published = False, None, 0
    new_jobs = []
    if provider_run.jobs:
        try:
            publication = publish_fn(provider_run.jobs)
            jobs_published = int(publication["jobs_published"])
            new_jobs = list(publication.get("new_jobs", []))
            database_ok = True
        except Exception as exc:
            print(f"[PUBLISH] database publication failed: {type(exc).__name__}: {exc}", file=sys.stderr)
    else:
        print("[PUBLISH] No valid provider jobs; database publication skipped", file=sys.stderr)

    try:
        receipt_errors = list(receipt_publish_fn(provider_run.receipts, trigger_source) or [])
    except Exception as exc:
        receipt_errors = [f"{type(exc).__name__}: {exc}"[:500]]
        print(f"[SCRAPE_RUN] receipt publication failed: {receipt_errors[0]}", file=sys.stderr)

    if database_ok:
        try:
            discord_ok = notify_fn(new_jobs)
        except Exception as exc:
            discord_ok = False
            print(f"[DISCORD] best-effort notification failed: {type(exc).__name__}: {exc}", file=sys.stderr)

    manifest = build_manifest(
        run_id=run_id,
        started_at_utc=started_at,
        finished_at_utc=_utc_iso(),
        duration_ms=max(0, int(round((time.monotonic() - started_clock) * 1000))),
        trigger_source=trigger_source,
        providers_expected=expected,
        provider_run=provider_run,
        jobs_published=jobs_published,
        database_publish_ok=database_ok,
        discord_notify_ok=discord_ok,
        receipt_write_errors=receipt_errors,
    )
    written_to = write_manifest_atomic(manifest, manifest_path)
    print(f"[MANIFEST] {written_to}")
    return manifest
