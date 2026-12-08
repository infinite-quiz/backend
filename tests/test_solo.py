def test_solo_start_answer_and_results(client):
    registration = client.post(
        "/api/auth/register",
        json={"email": "solo@example.test", "password": "secret12", "displayName": "SoloPlayer"},
    )
    assert registration.status_code == 200
    user_id = registration.json()["user"]["id"]
    start = client.post(
        "/api/quiz/start",
        json={
            "topic": "Космос",
            "count": 2,
            "difficulty": "easy",
            "player_name": "SoloPlayer",
            "user_id": user_id,
        },
    )
    assert start.status_code == 200, start.text
    body = start.json()
    session_id = body["session_id"]
    q0 = body["questions"][0]

    ans = client.post(
        f"/api/quiz/{session_id}/answer",
        json={"question_id": q0["id"], "selected_index": 0},
    )
    assert ans.status_code == 200
    assert "lives_left" in ans.json()

    sync = client.post(
        "/api/solo/results",
        headers={"Idempotency-Key": "solo-1"},
        json={
            "version": 1,
            "session_id": session_id,
            "answers": [
                {"question_id": q0["id"], "selected_index": 0},
            ],
        },
    )
    assert sync.status_code == 200
    assert sync.json()["status"] == "saved"

    # idempotent
    sync2 = client.post(
        "/api/solo/results",
        headers={"Idempotency-Key": "solo-1"},
        json={"version": 1, "session_id": session_id, "answers": []},
    )
    assert sync2.status_code == 200
    stats = client.get("/api/user/me/statistics?period=week")
    assert stats.status_code == 200
    assert stats.json()["statistics"] == {
        "totalAnswers": 1,
        "correctAnswers": int(ans.json()["is_correct"]),
        "bestStreak": int(ans.json()["is_correct"]),
    }
    assert stats.json()["topics"][0]["title"] == "Космос"
