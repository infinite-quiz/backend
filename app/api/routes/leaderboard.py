from fastapi import APIRouter, Depends, Query
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from app.api.deps_auth import get_current_user_optional
from app.db.models.user import User
from app.db.session import get_db

router = APIRouter()
SCOPE_LABELS = {
    "all": "в мире",
    "iron": "в Железе",
    "bronze": "в Бронзе",
    "silver": "в Серебре",
    "gold": "в Золоте",
    "platinum": "в Платине",
    "emerald": "в Изумруде",
    "diamond": "в Алмазе",
    "master": "среди Мастеров",
}


@router.get("/leaderboard")
def leaderboard(
    rank: str = Query(default="all"),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_current_user_optional),
):
    query = db.query(User)
    if rank != "all":
        query = query.filter(User.rank_tier == rank)
    rows = query.order_by(User.rank_points.desc(), User.id).limit(50).all()
    players = [
        {
            "id": player.id,
            "name": player.display_name or player.username,
            "handle": player.username,
            "rank": {"tier": player.rank_tier},
            "score": player.rank_points,
            "position": position,
        }
        for position, player in enumerate(rows, start=1)
    ]
    position = None
    if user is not None and (rank == "all" or user.rank_tier == rank):
        position = next((player["position"] for player in players if player["id"] == user.id), None)
        if position is None:
            position = 1 + query.filter(
                or_(
                    User.rank_points > user.rank_points,
                    and_(User.rank_points == user.rank_points, User.id < user.id),
                )
            ).count()

    me = None
    if user is not None:
        me = {
            "userId": user.id,
            "displayName": user.display_name or user.username,
            "rank": user.rank_tier,
            "rankPoints": user.rank_points,
            "place": position,
            "movement": 0,
        }
    return {
        "leaders": players[:3],
        "players": players[3:],
        "myPosition": position,
        "myMovement": 0,
        "scopeLabel": SCOPE_LABELS.get(rank, "в рейтинге"),
        "me": me,
    }
