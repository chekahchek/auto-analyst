from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models.artifact import Artifact
from app.models.dataset import Dataset
from app.models.message import Message
from app.models.session import Session
from app.services.dashboard import load_dashboard_for_delivery
from app.services.exceptions import DashboardNotFoundError, SessionNotFoundError


@dataclass
class SessionDetail:
    session: Session
    messages: Sequence[Message]
    has_dashboard: bool


async def load_messages(
    db: AsyncSession,
    session_id: UUID,
) -> Sequence[Message]:
    statement = (
        select(Message)
        .where(Message.session_id == session_id)
        .order_by(Message.sequence)
    )
    result = await db.exec(statement)
    return result.all()


async def list_user_sessions(
    db: AsyncSession,
    *,
    user_id: UUID,
) -> Sequence[tuple[Session, Dataset]]:
    statement = (
        select(Session, Dataset)
        .join(Dataset, Dataset.id == Session.dataset_id)
        .where(Dataset.user_id == user_id)
        .order_by(Session.updated_at.desc(), Session.created_at.desc())
    )
    result = await db.exec(statement)
    return result.all()


async def load_latest_artifact(
    db: AsyncSession,
    session_id: UUID,
) -> Artifact | None:
    statement = (
        select(Artifact)
        .where(Artifact.session_id == session_id)
        .order_by(Artifact.iteration.desc())
        .limit(1)
    )
    result = await db.exec(statement)
    return result.first()


async def _get_owned_session(
    db: AsyncSession,
    *,
    session_id: UUID,
    user_id: UUID,
) -> Session:
    statement = (
        select(Session)
        .join(Dataset, Dataset.id == Session.dataset_id)
        .where(
            Session.id == session_id,
            Dataset.user_id == user_id,
        )
    )
    result = await db.exec(statement)
    session = result.one_or_none()
    if session is None:
        raise SessionNotFoundError()

    return session


def _resolve_dashboard_path(storage_root: Path, dashboard_path: str) -> Path:
    path = Path(dashboard_path)
    if path.is_absolute():
        return path
    return (storage_root.resolve().parent / path).resolve()


async def get_session_detail(
    db: AsyncSession,
    *,
    session_id: UUID,
    user_id: UUID,
    storage_root: Path,
) -> SessionDetail:
    session = await _get_owned_session(db, session_id=session_id, user_id=user_id)
    messages = await load_messages(db, session_id)
    artifact = await load_latest_artifact(db, session_id)
    has_dashboard = bool(
        artifact
        and artifact.dashboard_path
        and _resolve_dashboard_path(storage_root, artifact.dashboard_path).is_file()
    )

    return SessionDetail(
        session=session,
        messages=messages,
        has_dashboard=has_dashboard,
    )


async def get_session_dashboard(
    db: AsyncSession,
    *,
    session_id: UUID,
    user_id: UUID,
    storage_root: Path,
) -> str:
    await _get_owned_session(db, session_id=session_id, user_id=user_id)
    artifact = await load_latest_artifact(db, session_id)
    if artifact is None or not artifact.dashboard_path:
        raise DashboardNotFoundError()

    dashboard_path = _resolve_dashboard_path(storage_root, artifact.dashboard_path)
    if not dashboard_path.is_file():
        raise DashboardNotFoundError()

    figures_dir = storage_root / "sessions" / str(session_id) / "figures"
    try:
        return await load_dashboard_for_delivery(dashboard_path, figures_dir)
    except FileNotFoundError as exc:
        raise DashboardNotFoundError() from exc
