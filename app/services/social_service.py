from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import and_, delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models.friendship import Friendship
from app.db.models.user import User
from app.schemas.social import (
    FriendEntry,
    FriendsResponse,
    FriendStatus,
    PlayerSearchItem,
    PlayerSearchResponse,
    PlayerSummary,
    PublicRank,
)


def _player(user: User) -> PlayerSummary:
    return PlayerSummary(
        id=user.id,
        displayName=user.display_name or user.username,
        handle=user.username,
        rank=PublicRank(tier=user.rank_tier, points=user.rank_points),
    )


def _status(friendship: Friendship, viewer_id: str) -> FriendStatus:
    if friendship.accepted_at is not None:
        return "friends"
    return "outgoing" if friendship.requester_id == viewer_id else "incoming"


def _entry(friendship: Friendship, player: User, viewer_id: str) -> FriendEntry:
    return FriendEntry(
        player=_player(player),
        status=_status(friendship, viewer_id),
        createdAt=friendship.created_at,
        acceptedAt=friendship.accepted_at,
    )


def _pair(user_id: str, other_id: str) -> tuple[str, str]:
    if user_id == other_id:
        raise HTTPException(status_code=422, detail="Choose another player")
    return (user_id, other_id) if user_id < other_id else (other_id, user_id)


def _player_or_404(db: Session, user_id: str) -> User:
    player = db.get(User, user_id)
    if player is None or player.email is None:
        raise HTTPException(status_code=404, detail="Player not found")
    return player


def _join_friendship(viewer_id: str):
    return or_(
        and_(Friendship.first_user_id == viewer_id, Friendship.second_user_id == User.id),
        and_(Friendship.second_user_id == viewer_id, Friendship.first_user_id == User.id),
    )


def search_players(
    db: Session, viewer_id: str, query: str, limit: int, offset: int,
) -> PlayerSearchResponse:
    term = query.strip().removeprefix("@").strip()
    if not term:
        raise HTTPException(status_code=422, detail="Enter a player name or handle")

    rows = db.execute(
        select(User, Friendship)
        .select_from(User)
        .outerjoin(Friendship, _join_friendship(viewer_id))
        .where(
            User.email.is_not(None),
            User.id != viewer_id,
            or_(
                User.username.icontains(term, autoescape=True),
                User.display_name.icontains(term, autoescape=True),
            ),
        )
        .order_by((func.lower(User.username) == term.lower()).desc(), User.username, User.id)
        .offset(offset)
        .limit(limit + 1)
    ).all()
    return PlayerSearchResponse(
        players=[
            PlayerSearchItem(
                **_player(player).model_dump(),
                friendshipStatus=_status(friendship, viewer_id) if friendship else "none",
            )
            for player, friendship in rows[:limit]
        ],
        nextOffset=offset + limit if len(rows) > limit else None,
    )


def list_friends(db: Session, viewer_id: str) -> FriendsResponse:
    rows = db.execute(
        select(User, Friendship)
        .select_from(User)
        .join(Friendship, _join_friendship(viewer_id))
        .order_by(Friendship.created_at.desc(), User.id)
    )
    groups: dict[FriendStatus, list[FriendEntry]] = {"friends": [], "incoming": [], "outgoing": []}
    for player, friendship in rows:
        entry = _entry(friendship, player, viewer_id)
        groups[entry.status].append(entry)
    return FriendsResponse(**groups)


def send_request(db: Session, viewer_id: str, other_id: str) -> FriendEntry:
    first, second = _pair(viewer_id, other_id)
    player = _player_or_404(db, other_id)
    friendship = db.get(Friendship, (first, second))
    if friendship is None:
        friendship = Friendship(first_user_id=first, second_user_id=second, requester_id=viewer_id)
        db.add(friendship)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            # A concurrent request for the same pair can win the insert.
            friendship = db.get(Friendship, (first, second))
            if friendship is None:
                _player_or_404(db, other_id)
                raise
    return _entry(friendship, player, viewer_id)


def accept_request(db: Session, viewer_id: str, other_id: str) -> FriendEntry:
    first, second = _pair(viewer_id, other_id)
    player = _player_or_404(db, other_id)
    friendship = db.scalars(
        update(Friendship)
        .where(
            Friendship.first_user_id == first,
            Friendship.second_user_id == second,
            Friendship.requester_id == other_id,
            Friendship.accepted_at.is_(None),
        )
        .values(accepted_at=datetime.now(timezone.utc))
        .returning(Friendship)
    ).one_or_none()
    if friendship is None:
        friendship = db.get(Friendship, (first, second))
        if friendship is None:
            raise HTTPException(status_code=404, detail="Friend request not found")
        if friendship.requester_id != other_id:
            raise HTTPException(status_code=403, detail="Only the recipient can accept")
        if friendship.accepted_at is None:
            raise HTTPException(status_code=409, detail="Friend request changed")
    result = _entry(friendship, player, viewer_id)
    db.commit()
    return result


def remove_relationship(
    db: Session, viewer_id: str, other_id: str, *, accepted: bool,
) -> None:
    first, second = _pair(viewer_id, other_id)
    removed = db.scalar(
        delete(Friendship)
        .where(
            Friendship.first_user_id == first,
            Friendship.second_user_id == second,
            Friendship.accepted_at.is_not(None) if accepted else Friendship.accepted_at.is_(None),
        )
        .returning(Friendship.requester_id)
    )
    if removed is None and db.get(Friendship, (first, second)) is not None:
        raise HTTPException(status_code=409, detail="Friendship has a different status")
    db.commit()
