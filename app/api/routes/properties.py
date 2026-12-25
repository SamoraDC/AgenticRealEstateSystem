"""Search and details of listings."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.data.source import in_order, unverified_filters
from app.models import Property, SearchCriteria
from app.orchestration.service import ListingNotFound
from config.settings import DataMode

from ..deps import App
from ..schemas import ApiResponse, ListingPage, ListingSearch

router = APIRouter(prefix="/api/properties", tags=["listings"])


@router.get("/search")
async def search(app: App, query: Annotated[ListingSearch, Query()]) -> ApiResponse[ListingPage]:
    """Return one page of the listings that match every filter."""
    criteria = SearchCriteria.model_validate(
        query.model_dump(include=set(SearchCriteria.model_fields))
    )
    found = in_order(await app.chat.source(query.mode).search(criteria), query.order)
    items = found[query.offset : query.offset + query.limit]
    return ApiResponse(
        data=ListingPage(
            items=items,
            total=len(found),
            offset=query.offset,
            not_checked=unverified_filters(items, criteria),
        )
    )


@router.get("/{property_id}")
async def details(app: App, property_id: str, mode: DataMode = "mock") -> ApiResponse[Property]:
    """Return one listing."""
    listing = await app.chat.source(mode).get(property_id)
    if listing is None:
        raise ListingNotFound
    return ApiResponse(data=listing)
