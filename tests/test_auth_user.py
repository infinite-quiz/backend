def test_register_login_me(client, unique_email):
    reg = client.post(
        "/api/auth/register",
        json={"email": unique_email, "password": "secret12", "displayName": "Alice"},
    )
    assert reg.status_code == 200, reg.text
    assert reg.json()["user"]["email"] == unique_email
    assert "quiz_session" in reg.cookies

    me = client.get("/api/user/me")
    assert me.status_code == 200
    assert me.json()["displayName"] == "Alice"
    assert me.json()["energy"] == {"current": 10, "max": 10}
    assert me.json()["rank"] == {"tier": "bronze", "points": 1000, "nextRankPoints": 1200}
    assert client.get("/api/user/me/achievements").json() == {
        "achievements": [],
        "summary": {"receivedCount": 0, "totalCount": 0},
        "nextAchievement": None,
    }

    client.post("/api/auth/logout")
    assert client.get("/api/user/me").status_code == 401

    login = client.post(
        "/api/auth/login",
        json={"email": unique_email, "password": "secret12"},
    )
    assert login.status_code == 200, login.text
    assert client.get("/api/user/me").status_code == 200


def test_leaderboard(client, unique_email):
    reg = client.post(
        "/api/auth/register",
        json={"email": unique_email, "password": "secret12", "displayName": "Bob"},
    )
    assert reg.status_code == 200, reg.text

    resp = client.get("/api/leaderboard?rank=bronze")
    assert resp.status_code == 200
    body = resp.json()
    assert "leaders" in body
    assert body["me"] is not None
    assert body["me"]["displayName"] == "Bob"
    assert body["myPosition"] == 1
    assert body["leaders"][0]["rank"] == {"tier": "bronze"}
    assert body["players"] == []
    assert client.get("/api/leaderboard?rank=silver").json()["myPosition"] is None
