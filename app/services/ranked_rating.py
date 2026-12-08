"""Rating rules shared by ranked matchmaking and match results."""

SIMILAR_RATING_GAP = 100
RANKED_WIN_POINTS = 25
_MIN_WIN_POINTS = 5
_POINTS_PER_ADJUSTMENT = 20


def points_for_win(winner_rating: int, loser_rating: int) -> int:
    gap = winner_rating - loser_rating
    excess = max(0, abs(gap) - SIMILAR_RATING_GAP)
    adjustment = min(
        RANKED_WIN_POINTS - _MIN_WIN_POINTS,
        (excess + _POINTS_PER_ADJUSTMENT - 1) // _POINTS_PER_ADJUSTMENT,
    )
    return RANKED_WIN_POINTS - adjustment if gap > 0 else RANKED_WIN_POINTS + adjustment
