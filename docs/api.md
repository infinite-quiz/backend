# API Contract — Solo Quiz

Base URL (local): `http://localhost:8000`  
Prefix: `/api`  
Interactive docs: `http://localhost:8000/docs`

Этот файл — **solo** (`/api/quiz/*`).  
**Ranked** (матчи + WebSocket): см. [ws.md](ws.md).

Все даты — ISO 8601. Ошибки FastAPI: `{ "detail": "..." }`.

---

## Health

### `GET /api/health`

**Response 200**
```json
{ "status": "ok", "version": "0.1.0" }
```

---

## Generate questions (stub / ML)

### `POST /api/quiz/generate`

Генерирует вопросы **без** создания игровой сессии. Использует stub или ML.

**Request**
```json
{
  "topic": "Космос",
  "count": 5,
  "difficulty": "medium",
  "language": "ru"
}
```

| Field | Type | Rules |
|-------|------|--------|
| topic | string | 1–255 |
| count | int | 1–20 |
| difficulty | string | `easy` \| `medium` \| `hard` |
| language | string | default `ru` |

**Response 200**
```json
{
  "topic": "Космос",
  "difficulty": "medium",
  "count": 5,
  "source": "stub",
  "questions": [
    {
      "text": "[Космос / medium] Сколько планет в Солнечной системе?",
      "options": ["7", "8", "9", "10"],
      "correct_index": 1,
      "explanation": "После исключения Плутона официально 8 планет."
    }
  ]
}
```

**Контракт для ML-сервиса** — тот же request/response body (поле `source` на стороне ML можно не слать; backend проставит `ml`).

---

## Start quiz

### `POST /api/quiz/start`

Создаёт сессию, генерирует вопросы, возвращает их **без** `correct_index`.

Игрок: если передан `user_id` — сессия привязывается к нему (404, если нет). Если `user_id` пустой, а `player_name` задан — находится или создаётся `User` с `username = player_name`. Без имени сессия анонимная (`user_id = null`).

**Request**
```json
{
  "topic": "История",
  "count": 5,
  "difficulty": "easy",
  "player_name": "Alex",
  "user_id": null,
  "language": "ru"
}
```

**Response 200**
```json
{
  "session_id": "uuid",
  "topic": "История",
  "difficulty": "easy",
  "lives_total": 3,
  "lives_left": 3,
  "score": 0,
  "status": "active",
  "user_id": "uuid",
  "questions": [
    {
      "id": "uuid",
      "order_index": 0,
      "text": "...",
      "options": ["A", "B", "C", "D"]
    }
  ]
}
```

---

## Get session

### `GET /api/quiz/{session_id}`

**Response 200** — см. `QuizSessionResponse` (вопросы без правильного ответа).  
**404** — сессия не найдена.

---

## Answer

### `POST /api/quiz/{session_id}/answer`

**Request**
```json
{
  "question_id": "uuid",
  "selected_index": 1
}
```

**Response 200**
```json
{
  "session_id": "uuid",
  "question_id": "uuid",
  "is_correct": false,
  "correct_index": 2,
  "lives_left": 2,
  "score": 0,
  "status": "active",
  "explanation": "..."
}
```

**409** — сессия не active / вопрос уже отвечен.  
**404** — сессия или вопрос не найдены.

Правила:
- верный ответ → `score += 1`
- неверный → `lives_left -= 1`
- `lives_left == 0` или все вопросы отвечены → `status = finished`

---

## Статусы сессии

| status | смысл |
|--------|--------|
| `active` | игра идёт |
| `finished` | жизни кончились или вопросы закончились |
| `abandoned` | зарезервировано |

---

Solo `POST /api/quiz/start` и `POST /api/quiz/{session_id}/answer` этот раздел не меняет.

---

## Auth token

### `POST /api/auth/token`

Заглушка входа: по уже существующему `user_id` выдаёт подписанный токен для WebSocket. Пароля нет.

**Request**
```json
{ "user_id": "uuid" }
```

**Response 200**
```json
{
  "access_token": "....",
  "token_type": "bearer",
  "user_id": "uuid",
  "expires_in": 86400
}
```

**404** — пользователь не найден.

---

## WebSocket

`WS /api/ws?token=<access_token>`

Тот же список `CORS_ORIGINS`, что у HTTP. Браузерный `Origin` вне списка отклоняется при рукопожатии. Токен можно передать и заголовком `Authorization: Bearer`.

События 1v1 (инвайт двух известных пользователей, без матчмейкинга) — в [docs/ws.md](ws.md).

---

## Frontend env

```env
VITE_API_URL=http://localhost:8000/api
VITE_WS_BASE_URL=ws://localhost:8000
```

Ranked-клиент подключается к `ws_url` из ответа `POST /api/ranked/matches` (см. [ws.md](ws.md)).
