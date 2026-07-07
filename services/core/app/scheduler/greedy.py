from __future__ import annotations

from datetime import datetime, time, timedelta
from uuid import uuid4

from app.domain.schemas import ConfirmedWorkItem, ScheduleBlock, ScheduleOption
from app.scheduler.reason_codes import (
    REASON_BEFORE_DEADLINE,
    REASON_NO_CONFLICT,
    REASON_USES_DEFAULT_DURATION,
    REASON_WITHIN_WORKING_HOURS,
)


def _parse_clock(clock_value: str) -> time:
    hour, minute = clock_value.split(":")
    return time(hour=int(hour), minute=int(minute))


def _overlaps(start_at: datetime, end_at: datetime, blocks: list[tuple[datetime, datetime]]) -> bool:
    return any(start_at < existing_end and end_at > existing_start for existing_start, existing_end in blocks)


def schedule_one_task(
    task: ConfirmedWorkItem,
    *,
    existing_blocks: list[tuple[datetime, datetime]],
    working_hours: dict,
    now: datetime | None = None,
) -> list[ScheduleOption]:
    reference = now or datetime.utcnow()
    duration_min = task.estimated_duration_min or 60
    start_clock = _parse_clock(working_hours["start"])
    end_clock = _parse_clock(working_hours["end"])
    feasible: list[ScheduleOption] = []

    for day_offset in range(0, 7):
        current_day = (reference + timedelta(days=day_offset)).replace(
            hour=start_clock.hour,
            minute=start_clock.minute,
            second=0,
            microsecond=0,
        )
        if current_day.weekday() not in working_hours["days"]:
            continue
        block_start = current_day
        block_end_limit = current_day.replace(hour=end_clock.hour, minute=end_clock.minute)
        while block_start + timedelta(minutes=duration_min) <= block_end_limit:
            block_end = block_start + timedelta(minutes=duration_min)
            if task.deadline_at and block_end > task.deadline_at:
                block_start += timedelta(minutes=30)
                continue
            if _overlaps(block_start, block_end, existing_blocks):
                block_start += timedelta(minutes=30)
                continue
            feasible.append(
                ScheduleOption(
                    option_id=str(uuid4()),
                    start_at=block_start,
                    end_at=block_end,
                    reason_codes=[
                        REASON_NO_CONFLICT,
                        REASON_WITHIN_WORKING_HOURS,
                        REASON_USES_DEFAULT_DURATION,
                    ]
                    + ([REASON_BEFORE_DEADLINE] if task.deadline_at else []),
                )
            )
            if len(feasible) >= 3:
                return feasible
            block_start += timedelta(hours=1)
        if len(feasible) >= 3:
            break
    return feasible


def build_schedule_block(task: ConfirmedWorkItem, option: ScheduleOption) -> ScheduleBlock:
    return ScheduleBlock(
        id=str(uuid4()),
        work_item_id=task.id,
        title=task.title,
        start_at=option.start_at,
        end_at=option.end_at,
        status="scheduled",
        reason_codes=option.reason_codes,
        payload={"parent_kind": task.kind},
    )
