from collections import Counter
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, union_all
from sqlalchemy.orm import Session

from app.api.deps_auth import get_current_user
from app.db.models.quiz import Answer, QuizSession
from app.db.models.ranked import Match, MatchPlayer, RoundAnswer
from app.db.models.user import User
from app.db.session import get_db
from app.services import auth_service

router = APIRouter()


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return auth_service.public_profile(user)


@router.get("/me/statistics")
def statistics(
    period: str = Query(default="all", pattern="^(week|month|all)$"),
    expected_user_id: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if expected_user_id and expected_user_id != user.id:
        raise HTTPException(status_code=403, detail="expected_user_id mismatch")
    solo = (
        select(Answer.id, Answer.answered_at, Answer.is_correct, QuizSession.topic)
        .join(QuizSession)
        .where(QuizSession.user_id == user.id)
    )
    ranked = (
        select(RoundAnswer.id, RoundAnswer.answered_at, RoundAnswer.is_correct, Match.topic)
        .join(MatchPlayer, RoundAnswer.player_id == MatchPlayer.id)
        .join(Match, MatchPlayer.match_id == Match.id)
        .where(MatchPlayer.user_id == user.id)
    )
    answers = union_all(solo, ranked).subquery()
    query = select(answers).order_by(answers.c.answered_at, answers.c.id)
    if period != "all":
        today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        days = 7 if period == "week" else 30
        query = query.where(answers.c.answered_at >= today - timedelta(days=days - 1))

    activity: Counter[str] = Counter()
    topic_totals: Counter[str] = Counter()
    topic_correct: Counter[str] = Counter()
    correct = streak = best_streak = 0
    for _, answered_at, is_correct, topic in db.execute(query):
        day = (
            answered_at.astimezone(timezone.utc).date()
            if answered_at.tzinfo is not None
            else answered_at.date()
        )
        activity[day.isoformat()] += 1
        if topic:
            topic_totals[topic] += 1
            topic_correct[topic] += int(is_correct)
        correct += int(is_correct)
        streak = streak + 1 if is_correct else 0
        best_streak = max(best_streak, streak)

    return {
        "statistics": {
            "totalAnswers": sum(activity.values()),
            "correctAnswers": correct,
            "bestStreak": best_streak,
        },
        "activity": [
            {"date": day, "totalAnswers": total} for day, total in activity.items()
        ],
        "topics": [
            {
                "topicId": topic,
                "title": topic,
                "totalAnswers": total,
                "correctAnswers": topic_correct[topic],
            }
            for topic, total in topic_totals.most_common()
        ],
    }


@router.get("/me/achievements")
def achievements(
    filter: str = Query(default="all", pattern="^(all|received|progress)$"),
    expected_user_id: str | None = Query(default=None),
    user: User = Depends(get_current_user),
):
    if expected_user_id and expected_user_id != user.id:
        raise HTTPException(status_code=403, detail="expected_user_id mismatch")
    return {
        "summary": {"receivedCount": 0, "totalCount": 0},
        "achievements": [],
        "nextAchievement": None,
    }
