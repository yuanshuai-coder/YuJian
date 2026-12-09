from fastapi import APIRouter

from backend.api.dependencies import User
from backend.schemas.search import SearchRequest
from backend.services import search as service


router = APIRouter(tags=["智能找房"])


@router.post("/agent/search")
def recommend(body: SearchRequest, user: User):
    return service.search(body, user)


@router.get("/agent/search/options")
def options(user: User):
    return service.options(user)
