def register(client, handle, display_name):
    response = client.post(
        "/api/auth/register",
        json={
            "email": f"{handle}@example.test",
            "password": "secret-password",
            "displayName": display_name,
        },
    )
    assert response.status_code == 200, response.text
    headers = {"Authorization": f"Bearer {response.cookies['quiz_session']}"}
    client.cookies.clear()
    return response.json()["user"]["id"], headers


def test_search_players(client):
    owner, headers = register(client, "owner", "Ada Owner")
    ada, _ = register(client, "ada", "Ada Lovelace")
    _, _ = register(client, "analyst", "Dr Ada")
    register(client, "other", "Other Player")

    path = "/api/user/search"
    assert client.get(path, params={"q": "ada"}, headers={"X-User-Id": owner}).status_code == 401
    assert client.get(path, params={"q": " @ "}, headers=headers).status_code == 422
    assert client.get(path, params={"q": "%"}, headers=headers).json()["players"] == []

    first = client.get(path, params={"q": "@ADA", "limit": 1}, headers=headers)
    assert first.status_code == 200, first.text
    assert first.json() == {
        "players": [
            {
                "id": ada,
                "displayName": "Ada Lovelace",
                "handle": "ada",
                "rank": {"tier": "bronze", "points": 1000},
                "friendshipStatus": "none",
            }
        ],
        "nextOffset": 1,
    }
    second = client.get(path, params={"q": "ada", "offset": 1}, headers=headers).json()
    assert [player["handle"] for player in second["players"]] == ["analyst"]
    assert second["nextOffset"] is None


def test_friend_requests_and_friends(client):
    alice, alice_headers = register(client, "alice", "Alice")
    bob, bob_headers = register(client, "bob", "Bob")
    _, eve_headers = register(client, "eve", "Eve")

    path = "/api/friends"
    requests = f"{path}/requests"
    accept = f"{requests}/{alice}/accept"
    assert client.get(path, headers={"X-User-Id": alice}).status_code == 401
    assert client.post(requests, json={"userId": alice}, headers=alice_headers).status_code == 422
    assert client.post(requests, json={"userId": "missing"}, headers=alice_headers).status_code == 404

    first = client.post(requests, json={"userId": bob}, headers=alice_headers)
    assert first.status_code == 200, first.text
    assert first.json()["status"] == "outgoing"
    assert client.post(requests, json={"userId": bob}, headers=alice_headers).json() == first.json()
    assert client.post(requests, json={"userId": alice}, headers=bob_headers).json()["status"] == "incoming"
    assert client.get(path, headers=bob_headers).json()["incoming"][0]["player"]["id"] == alice
    assert client.get(path, headers=alice_headers).json()["outgoing"] == [first.json()]
    assert client.get(path, headers=eve_headers).json() == {"friends": [], "incoming": [], "outgoing": []}
    assert client.post(accept, headers=eve_headers).status_code == 404
    assert client.post(f"{requests}/{bob}/accept", headers=alice_headers).status_code == 403
    assert client.delete(f"{path}/{bob}", headers=alice_headers).status_code == 409

    accepted = client.post(accept, headers=bob_headers)
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["status"] == "friends"
    assert accepted.json()["acceptedAt"] is not None
    assert client.post(accept, headers=bob_headers).json() == accepted.json()
    assert client.get(path, headers=alice_headers).json()["friends"][0]["player"]["id"] == bob
    search = client.get("/api/user/search", params={"q": "bob"}, headers=alice_headers)
    assert search.json()["players"][0]["friendshipStatus"] == "friends"
    assert client.delete(f"{requests}/{bob}", headers=alice_headers).status_code == 409

    for _ in range(2):
        assert client.delete(f"{path}/{alice}", headers=bob_headers).status_code == 204
    assert client.get(path, headers=alice_headers).json()["friends"] == []

    client.post(requests, json={"userId": bob}, headers=alice_headers)
    assert client.delete(f"{requests}/{alice}", headers=bob_headers).status_code == 204
    client.post(requests, json={"userId": bob}, headers=alice_headers)
    assert client.delete(f"{requests}/{bob}", headers=alice_headers).status_code == 204
    assert client.get(path, headers=bob_headers).json()["incoming"] == []
