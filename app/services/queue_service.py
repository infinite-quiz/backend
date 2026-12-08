"""In-memory ranked matchmaking queue."""

from __future__ import annotations

import secrets
import time
from dataclasses import dataclass, field
from threading import Lock

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models.ranked import Match, MatchStatus
from app.db.models.user import INITIAL_RANK_POINTS, User
from app.schemas.ranked import (
    CreateMatchRequest,
    JoinMatchRequest,
    MatchResponse,
    QueueTicketResponse,
    RankedCurrentResponse,
)
from app.services import ranked_service
from app.services.ranked_rating import SIMILAR_RATING_GAP


@dataclass
class QueueTicket:
    ticket_id: str
    user_id: str
    display_name: str | None
    rank_points: int
    status: str = "searching"  # searching | matched | cancelled | expired
    revision: int = 1
    match_id: str | None = None
    ws_url: str | None = None
    reason: str | None = None
    created_at: float = field(default_factory=time.monotonic)


_TICKETS: dict[str, QueueTicket] = {}
_USER_TICKET: dict[str, str] = {}
_WAITING: list[str] = []  # ticket_ids
_LOCK = Lock()


def _to_response(t: QueueTicket) -> QueueTicketResponse:
    return QueueTicketResponse(
        ticket_id=t.ticket_id,
        status=t.status,  # type: ignore[arg-type]
        revision=t.revision,
        match_id=t.match_id,
        ws_url=t.ws_url,
        reason=t.reason,
    )


def _refresh_ticket(db: Session, ticket: QueueTicket) -> None:
    if ticket.status != "matched":
        return
    status = db.scalar(select(Match.status).where(Match.id == ticket.match_id))
    if status is None or status in {MatchStatus.finished, MatchStatus.cancelled}:
        ticket.status = "expired"
        ticket.reason = "match_ended"
        ticket.revision += 1
        if _USER_TICKET.get(ticket.user_id) == ticket.ticket_id:
            _USER_TICKET.pop(ticket.user_id)


def enqueue(db: Session, user_id: str, display_name: str | None) -> QueueTicketResponse:
    with _LOCK:
        ticket = _TICKETS.get(_USER_TICKET.get(user_id, ""))
        if ticket is not None:
            _refresh_ticket(db, ticket)
            if ticket.status == "searching":
                _try_match(db)
            if ticket.status in {"searching", "matched"}:
                return _to_response(ticket)

        ticket_id = secrets.token_urlsafe(8)
        rank_points = db.scalar(select(User.rank_points).where(User.id == user_id))
        ticket = QueueTicket(
            ticket_id=ticket_id,
            user_id=user_id,
            display_name=display_name,
            rank_points=rank_points if rank_points is not None else INITIAL_RANK_POINTS,
        )
        _TICKETS[ticket_id] = ticket
        _USER_TICKET[user_id] = ticket_id
        _WAITING.append(ticket_id)
        _try_match(db)
        return _to_response(ticket)


def cancel(db: Session, ticket_id: str, user_id: str) -> QueueTicketResponse:
    with _LOCK:
        ticket = _TICKETS.get(ticket_id)
        if ticket is None:
            raise HTTPException(status_code=404, detail="Ticket not found")
        if ticket.user_id != user_id:
            raise HTTPException(status_code=403, detail="Not your ticket")
        _refresh_ticket(db, ticket)
        if ticket.status == "matched":
            raise HTTPException(
                status_code=409,
                detail={"message": "Match already assigned", "match_id": ticket.match_id},
            )
        if ticket.status == "searching":
            ticket.status = "cancelled"
            ticket.reason = "user_cancelled"
            ticket.revision += 1
            if ticket_id in _WAITING:
                _WAITING.remove(ticket_id)
        return _to_response(ticket)


def _rating_window(wait_seconds: float) -> float:
    if wait_seconds >= 60:
        return float("inf")
    if wait_seconds >= 30:
        return 400
    if wait_seconds >= 15:
        return 200
    return SIMILAR_RATING_GAP


def _assign_match(ticket: QueueTicket, match: MatchResponse) -> None:
    ticket.status = "matched"
    ticket.match_id = match.match_id
    ticket.ws_url = match.ws_url
    ticket.revision += 1
    _WAITING.remove(ticket.ticket_id)


def _restore_active_match(db: Session, ticket: QueueTicket) -> bool:
    active = ranked_service.find_active_match_for_user(db, ticket.user_id)
    if active is None:
        return False
    _assign_match(ticket, active)
    return True


def _try_match(db: Session) -> None:
    waiting = [_TICKETS[ticket_id] for ticket_id in _WAITING]
    now = time.monotonic()
    settings = get_settings()
    for host_index, host in enumerate(waiting):
        if host.status != "searching":
            continue
        # Older tickets have already had first choice. Stable order breaks ties.
        guest = min(
            (ticket for ticket in waiting[host_index + 1 :] if ticket.status == "searching"),
            key=lambda ticket: abs(ticket.rank_points - host.rank_points),
            default=None,
        )
        if guest is None:
            break
        if abs(guest.rank_points - host.rank_points) > _rating_window(now - host.created_at):
            continue
        if _restore_active_match(db, host) or _restore_active_match(db, guest):
            continue

        match = ranked_service.create_match(
            db,
            CreateMatchRequest(
                user_id=host.user_id,
                display_name=host.display_name,
                topic_candidates=settings.ranked_topic_list,
                round_count=settings.ranked_default_rounds,
                round_seconds=settings.ranked_round_seconds,
            ),
            opponent=JoinMatchRequest(user_id=guest.user_id, display_name=guest.display_name),
        )
        _assign_match(host, match)
        _assign_match(guest, match)


def get_current(db: Session, user_id: str) -> RankedCurrentResponse:
    with _LOCK:
        ticket = _TICKETS.get(_USER_TICKET.get(user_id, ""))
        if ticket is not None:
            _refresh_ticket(db, ticket)
            if ticket.status == "searching" and not _restore_active_match(db, ticket):
                _try_match(db)
            if ticket.status == "searching":
                return RankedCurrentResponse(
                    status="searching",
                    ticket_id=ticket.ticket_id,
                    queue=_to_response(ticket),
                )

            if ticket.status == "matched" and ticket.match_id:
                match = ranked_service.get_match(db, ticket.match_id, viewer_user_id=user_id)
                return RankedCurrentResponse(
                    status="matched",
                    ticket_id=ticket.ticket_id,
                    match_id=ticket.match_id,
                    ws_url=ticket.ws_url,
                    queue=_to_response(ticket),
                    match=match,
                )

    # active match for user without ticket
    active = ranked_service.find_active_match_for_user(db, user_id)
    if active is not None:
        return RankedCurrentResponse(
            status="matched",
            match_id=active.match_id,
            ws_url=active.ws_url,
            match=active,
        )

    return RankedCurrentResponse(status="idle")
