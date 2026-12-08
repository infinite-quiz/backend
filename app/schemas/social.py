from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field, field_validator

FriendStatus = Literal["incoming", "outgoing", "friends"]


class PublicRank(BaseModel):
    tier: str
    points: int


class PlayerSummary(BaseModel):
    id: str
    displayName: str
    handle: str
    rank: PublicRank


class PlayerSearchItem(PlayerSummary):
    friendshipStatus: FriendStatus | Literal["none"]


class PlayerSearchResponse(BaseModel):
    players: list[PlayerSearchItem]
    nextOffset: int | None


class FriendRequest(BaseModel):
    userId: str = Field(min_length=1, max_length=36)


class FriendEntry(BaseModel):
    player: PlayerSummary
    status: FriendStatus
    createdAt: datetime
    acceptedAt: datetime | None

    @field_validator("createdAt", "acceptedAt")
    @classmethod
    def as_utc(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value


class FriendsResponse(BaseModel):
    friends: list[FriendEntry]
    incoming: list[FriendEntry]
    outgoing: list[FriendEntry]
