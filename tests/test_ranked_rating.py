import pytest

from app.db.models.user import User
from app.db.session import SessionLocal
from app.services import queue_service
from app.services.ranked_rating import points_for_win


def _seed_ratings(**ratings):
    with SessionLocal.begin() as db:
        db.add_all(
            User(id=user_id, username=user_id, rank_points=points)
            for user_id, points in ratings.items()
        )


def _queue(client, user_id):
    response = client.post("/api/ranked/queue", json={"user_id": user_id})
    assert response.status_code == 200
    return response.json()


def _current(client, user_id):
    response = client.get("/api/ranked/current", params={"user_id": user_id})
    assert response.status_code == 200
    return response.json()


def test_search_widens_on_poll_and_still_picks_the_closest(client):
    _seed_ratings(waiting=1000, far=2000, closer=1500)
    ticket = _queue(client, "waiting")
    assert ticket["status"] == "searching"
    assert _queue(client, "far")["status"] == "searching"
    assert _queue(client, "closer")["status"] == "searching"

    waiting = queue_service._TICKETS[ticket["ticket_id"]]
    waiting.created_at -= 45
    assert _current(client, "waiting")["status"] == "searching"

    waiting.created_at -= 16
    result = _current(client, "waiting")
    assert result["status"] == "matched"
    assert {player["user_id"] for player in result["match"]["players"]} == {"waiting", "closer"}
    assert _current(client, "closer")["match_id"] == result["match_id"]
    assert _current(client, "far")["status"] == "searching"


def test_search_skips_older_ineligible_ticket_and_expands_before_timeout(client):
    _seed_ratings(far=2000, first=1000, comparable=1175)
    assert _queue(client, "far")["status"] == "searching"
    ticket = _queue(client, "first")
    assert _queue(client, "comparable")["status"] == "searching"

    queue_service._TICKETS[ticket["ticket_id"]].created_at -= 16
    result = _current(client, "first")
    assert {player["user_id"] for player in result["match"]["players"]} == {"first", "comparable"}
    assert _current(client, "far")["status"] == "searching"


@pytest.mark.parametrize(
    ("winner", "loser", "points"),
    [
        (1000, 1000, 25),
        (1200, 1100, 25),
        (1100, 1200, 25),
        (1500, 1200, 15),
        (1200, 1500, 35),
        (2500, 1000, 5),
        (1000, 2500, 45),
    ],
)
def test_points_for_win(winner, loser, points):
    assert points_for_win(winner, loser) == points


@pytest.mark.parametrize(
    ("winner_points", "loser_points", "reward", "loss"),
    [(1210, 1130, 25, 25), (1500, 1200, 15, 15), (1200, 1500, 35, 35), (10, 4, 25, 4)],
)
def test_surrender_updates_both_players_once(client, winner_points, loser_points, reward, loss):
    _seed_ratings(winner=winner_points, loser=loser_points)
    created = client.post("/api/ranked/matches", json={"user_id": "winner"})
    assert created.status_code == 200
    match_id = created.json()["match_id"]
    path = f"/api/ranked/matches/{match_id}"
    assert client.post(f"{path}/join", json={"user_id": "loser"}).status_code == 200

    for _ in range(2):
        result = client.post(f"{path}/leave", json={"user_id": "loser"})
        assert result.status_code == 200
        assert result.json()["rating_delta"] == -loss
    assert client.get(path, params={"user_id": "winner"}).json()["rating_delta"] == reward

    with SessionLocal() as db:
        assert db.get(User, "winner").rank_points == winner_points + reward
        assert db.get(User, "loser").rank_points == loser_points - loss
