from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.api.deps_auth import get_session_user
from app.db.models.user import User
from app.db.session import get_db
from app.schemas.social import FriendEntry, FriendRequest, FriendsResponse
from app.services import social_service

router = APIRouter()


@router.get("")
def list_friends(
    db: Session = Depends(get_db),
    user: User = Depends(get_session_user),
) -> FriendsResponse:
    return social_service.list_friends(db, user.id)


@router.post("/requests")
def send_request(
    payload: FriendRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_session_user),
) -> FriendEntry:
    return social_service.send_request(db, user.id, payload.userId)


@router.post("/requests/{user_id}/accept")
def accept_request(
    user_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_session_user),
) -> FriendEntry:
    return social_service.accept_request(db, user.id, user_id)


@router.delete("/requests/{user_id}", status_code=204)
def remove_request(
    user_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_session_user),
) -> Response:
    social_service.remove_relationship(db, user.id, user_id, accepted=False)
    return Response(status_code=204)


@router.delete("/{user_id}", status_code=204)
def remove_friend(
    user_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_session_user),
) -> Response:
    social_service.remove_relationship(db, user.id, user_id, accepted=True)
    return Response(status_code=204)
