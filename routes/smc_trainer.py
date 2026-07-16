"""API routes for SMC Trainer: label examples and retrieve them.

Added tagging, versioning and export endpoints to support the UI and ML workflows.
"""
from typing import List, Optional
import logging
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import PlainTextResponse, JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from database.connection import get_session
from services.smc_trainer import SMCTrainerService
from models.market import Timeframe
from routes.rule_schemas import TradingRuleResponse
from pydantic import BaseModel, ConfigDict
from datetime import datetime

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/trainer", tags=["trainer"])


class SaveExampleRequest(BaseModel):
    timeframe: str
    label: str
    candlestick_id: Optional[int] = None
    user_id: Optional[int] = None
    notes: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class SaveExampleResponse(BaseModel):
    id: int
    timeframe: str
    label: str
    candlestick_id: Optional[int]
    user_id: Optional[int]
    notes: Optional[str]
    tags: Optional[str] = None
    version: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TagRequest(BaseModel):
    tag: str

    model_config = ConfigDict(from_attributes=True)


class VersionRequest(BaseModel):
    notes: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class UpdateExampleRequest(BaseModel):
    timeframe: Optional[str] = None
    label: Optional[str] = None
    candlestick_id: Optional[int] = None
    user_id: Optional[int] = None
    notes: Optional[str] = None
    tags: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


@router.post("/examples", response_model=SaveExampleResponse, status_code=status.HTTP_201_CREATED)
async def save_example(request: SaveExampleRequest, session: AsyncSession = Depends(get_session)) -> SaveExampleResponse:
    """Save a user-labeled SMC example."""
    svc = SMCTrainerService(session)
    try:
        tf = Timeframe(request.timeframe)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid timeframe")

    ex = await svc.save_example(tf, request.label, candlestick_id=request.candlestick_id, user_id=request.user_id, notes=request.notes)
    await session.commit()
    return SaveExampleResponse.model_validate(ex)


@router.get("/examples", response_model=List[SaveExampleResponse], status_code=status.HTTP_200_OK)
async def list_examples(timeframe: Optional[str] = None, limit: int = 100, session: AsyncSession = Depends(get_session)) -> List[SaveExampleResponse]:
    """List recent SMC examples."""
    svc = SMCTrainerService(session)
    tf = None
    if timeframe:
        try:
            tf = Timeframe(timeframe)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid timeframe")

    exs = await svc.list_examples(timeframe=tf, limit=limit)
    return [SaveExampleResponse.model_validate(e) for e in exs]


@router.get("/examples/search", response_model=List[SaveExampleResponse], status_code=status.HTTP_200_OK)
async def search_examples(
    label: Optional[str] = None,
    timeframe: Optional[str] = None,
    user_id: Optional[int] = None,
    limit: int = 100,
    session: AsyncSession = Depends(get_session),
) -> List[SaveExampleResponse]:
    """Search SMC examples by label, timeframe, or user."""
    svc = SMCTrainerService(session)
    tf = None
    if timeframe:
        try:
            tf = Timeframe(timeframe)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid timeframe")

    exs = await svc.search_examples(label=label, timeframe=tf, user_id=user_id, limit=limit)
    return [SaveExampleResponse.model_validate(e) for e in exs]


@router.get("/examples/export", status_code=status.HTTP_200_OK)
async def export_examples(fmt: Optional[str] = "json", timeframe: Optional[str] = None, limit: int = 100, session: AsyncSession = Depends(get_session)):
    """Export examples as JSON or CSV for use by the UI or ML tooling.

    Query params:
        fmt: 'json' or 'csv'
        timeframe: optional timeframe filter
        limit: number of examples to export
    """
    svc = SMCTrainerService(session)
    tf = None
    if timeframe:
        try:
            tf = Timeframe(timeframe)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid timeframe")

    try:
        res = await svc.export_examples(fmt=fmt or "json", timeframe=tf, limit=limit)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    if (fmt or "json").lower() == "json":
        return JSONResponse(content=res)
    # csv
    return PlainTextResponse(content=res, media_type="text/csv")


@router.get("/examples/{example_id}", response_model=SaveExampleResponse, status_code=status.HTTP_200_OK)
async def get_example(example_id: int, session: AsyncSession = Depends(get_session)) -> SaveExampleResponse:
    """Retrieve a saved example by ID."""
    svc = SMCTrainerService(session)
    ex = await svc.get_example(example_id)
    if not ex:
        raise HTTPException(status_code=404, detail="Example not found")
    return SaveExampleResponse.model_validate(ex)


@router.patch("/examples/{example_id}", response_model=SaveExampleResponse, status_code=status.HTTP_200_OK)
async def update_example(example_id: int, request: UpdateExampleRequest, session: AsyncSession = Depends(get_session)) -> SaveExampleResponse:
    """Update an existing SMC example."""
    svc = SMCTrainerService(session)
    tf = None
    if request.timeframe is not None:
        try:
            tf = Timeframe(request.timeframe)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid timeframe")

    ex = await svc.update_example(
        example_id,
        timeframe=tf,
        label=request.label,
        notes=request.notes,
        candlestick_id=request.candlestick_id,
        tags=request.tags,
    )
    if not ex:
        raise HTTPException(status_code=404, detail="Example not found")
    await session.commit()
    return SaveExampleResponse.model_validate(ex)


@router.delete("/examples/{example_id}", status_code=status.HTTP_200_OK)
async def delete_example(example_id: int, session: AsyncSession = Depends(get_session)) -> dict:
    """Delete a saved example by ID."""
    svc = SMCTrainerService(session)
    ok = await svc.delete_example(example_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Example not found")
    await session.commit()
    return {"deleted": example_id}


@router.post("/examples/{example_id}/tags", response_model=SaveExampleResponse)
async def add_tag(example_id: int, req: TagRequest, session: AsyncSession = Depends(get_session)) -> SaveExampleResponse:
    """Add a tag to an example."""
    svc = SMCTrainerService(session)
    ex = await svc.add_tag(example_id, req.tag)
    if not ex:
        raise HTTPException(status_code=404, detail="Example not found")
    await session.commit()
    return SaveExampleResponse.model_validate(ex)


@router.delete("/examples/{example_id}/tags/{tag}", response_model=SaveExampleResponse)
async def remove_tag(example_id: int, tag: str, session: AsyncSession = Depends(get_session)) -> SaveExampleResponse:
    """Remove a tag from an example."""
    svc = SMCTrainerService(session)
    ex = await svc.remove_tag(example_id, tag)
    if not ex:
        raise HTTPException(status_code=404, detail="Example not found")
    await session.commit()
    return SaveExampleResponse.model_validate(ex)


@router.post("/examples/{example_id}/versions", response_model=SaveExampleResponse, status_code=status.HTTP_201_CREATED)
async def create_version(example_id: int, req: VersionRequest, session: AsyncSession = Depends(get_session)) -> SaveExampleResponse:
    """Create a new version of an example. Returns the created version row."""
    svc = SMCTrainerService(session)
    ex = await svc.create_new_version(example_id, notes=req.notes)
    if not ex:
        raise HTTPException(status_code=404, detail="Example not found")
    await session.commit()
    return SaveExampleResponse.model_validate(ex)


@router.post("/examples/{example_id}/promote", response_model=TradingRuleResponse, status_code=status.HTTP_201_CREATED)
async def promote_example(example_id: int, target_user_id: Optional[int] = None, session: AsyncSession = Depends(get_session)) -> TradingRuleResponse:
    """Promote a saved SMC example into a persistent trading rule."""
    svc = SMCTrainerService(session)
    rule = await svc.promote_example_to_rule(example_id, target_user_id=target_user_id)
    if not rule:
        raise HTTPException(status_code=404, detail="Example not found or cannot promote")
    await session.commit()
    return TradingRuleResponse.model_validate(rule)
