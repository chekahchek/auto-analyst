from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlmodel.ext.asyncio.session import AsyncSession

from app.database import get_db
from app.dependencies import get_current_user, get_storage_service
from app.models.message import MessageRole
from app.models.user import User
from app.services.chat import run_chat_turn
from app.services.exceptions import (
    AnalysisFailedError,
    DashboardNotFoundError,
    SessionNotFoundError,
)
from app.services.sessions import (
    get_session_dashboard,
    get_session_detail,
    list_user_sessions,
)
from app.services.storage import DatasetStorageService

router = APIRouter(prefix="/sessions", tags=["sessions"])


class ChatRequest(BaseModel):
    message: str = Field(
        min_length=1,
        description="Question or instruction to send to the analyst.",
    )


class SessionSummaryResponse(BaseModel):
    session_id: UUID
    dataset_id: UUID
    original_filename: str
    data_type: str | list[str] | None
    created_at: datetime
    updated_at: datetime


class SessionDetailResponse(BaseModel):
    session_id: UUID
    dataset_id: UUID
    created_at: datetime
    updated_at: datetime
    messages: list[dict[str, str | datetime]]
    has_dashboard: bool = Field(
        description="Whether a dashboard is available to fetch for this session."
    )


class ChatResponse(BaseModel):
    message: dict[str, str]
    dashboard_html: str | None = Field(
        description=(
            "Updated dashboard HTML when this turn generates or edits one; "
            "otherwise null."
        )
    )


@router.get(
    "",
    response_model=list[SessionSummaryResponse],
    summary="List sessions",
    description=(
        "List sessions owned by the current user, ordered from most recently "
        "active to least recently active. Each item includes the dataset "
        "filename and profile data type for display in a session sidebar."
    ),
)
async def list_sessions(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    sessions = await list_user_sessions(db, user_id=current_user.id)
    return [
        {
            "session_id": str(session.id),
            "dataset_id": str(dataset.id),
            "original_filename": dataset.original_filename,
            "data_type": dataset.data_type,
            "created_at": session.created_at,
            "updated_at": session.updated_at,
        }
        for session, dataset in sessions
    ]


@router.get(
    "/{session_id}",
    response_model=SessionDetailResponse,
    summary="Get session details",
    description=(
        "Return a session's metadata, ordered conversation history, and a "
        "`has_dashboard` flag. Fetch dashboard HTML from the dashboard endpoint "
        "when the user opens it. Only the dataset owner can access the session."
    ),
)
async def get_session(
    session_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
    storage_service: Annotated[DatasetStorageService, Depends(get_storage_service)],
):
    try:
        detail = await get_session_detail(
            db,
            session_id=session_id,
            user_id=current_user.id,
            storage_root=storage_service.storage_root,
        )
    except SessionNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        ) from exc

    return {
        "session_id": str(detail.session.id),
        "dataset_id": str(detail.session.dataset_id),
        "created_at": detail.session.created_at,
        "updated_at": detail.session.updated_at,
        "messages": [
            {
                "id": str(message.id),
                "role": message.role.value,
                "content": message.content,
                "created_at": message.created_at,
            }
            for message in detail.messages
        ],
        "has_dashboard": detail.has_dashboard,
    }


@router.get(
    "/{session_id}/dashboard",
    response_model=dict[str, str],
    summary="Get a session dashboard",
    description=(
        "Return the latest dashboard with Plotly figures materialized inline. "
        "Use this when the user opens the dashboard panel. Returns 404 if the "
        "session has no available dashboard."
    ),
    responses={404: {"description": "Session or dashboard not found."}},
)
async def get_dashboard(
    session_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
    storage_service: Annotated[DatasetStorageService, Depends(get_storage_service)],
):
    try:
        dashboard_html = await get_session_dashboard(
            db,
            session_id=session_id,
            user_id=current_user.id,
            storage_root=storage_service.storage_root,
        )
    except SessionNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        ) from exc
    except DashboardNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Dashboard not found for this session",
        ) from exc

    return {"dashboard_html": dashboard_html}


@router.post(
    "/{session_id}/chat",
    response_model=ChatResponse,
    summary="Send a message to a session",
    description=(
        "Send a user message to the analyst. The response contains the "
        "assistant's reply and, when generated or updated, dashboard HTML."
    ),
)
async def chat(
    session_id: UUID,
    payload: ChatRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
    storage_service: Annotated[DatasetStorageService, Depends(get_storage_service)],
):
    question = payload.message.strip()
    if not question:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Message must not be blank",
        )

    try:
        turn = await run_chat_turn(
            db,
            session_id=session_id,
            user_id=current_user.id,
            question=question,
            graph=request.app.state.analyst_graph,
            max_analyst_llm_calls=request.app.state.settings.max_analyst_llm_calls,
            storage_root=storage_service.storage_root,
        )
    except SessionNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        ) from exc
    except AnalysisFailedError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Analysis failed. Reference ID: {exc.reference_id}",
        ) from exc

    return {
        "message": {"role": MessageRole.ASSISTANT.value, "content": turn.final_message},
        "dashboard_html": turn.dashboard_html,
    }
