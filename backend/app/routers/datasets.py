from typing import Annotated
from uuid import UUID

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    HTTPException,
    Request,
    UploadFile,
    status,
)
from pydantic import BaseModel
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession
from app.database import get_db
from app.dependencies import get_current_user, get_storage_service
from app.models.dataset import Dataset
from app.models.session import Session
from app.models.user import User
from app.services.exceptions import InvalidFileError, MalformedCSVError, StorageError
from app.services.storage import DatasetStorageService
from app.services.profiling import update_dataset_profile

router = APIRouter(prefix="/datasets", tags=["datasets"])


class DatasetUploadResponse(BaseModel):
    dataset_id: UUID
    session_id: UUID
    original_filename: str
    storage_path: str


class SessionCreatedResponse(BaseModel):
    session_id: UUID


@router.post(
    "/",
    status_code=status.HTTP_201_CREATED,
    response_model=DatasetUploadResponse,
    summary="Upload a CSV dataset",
    description=(
        "Validate and store a CSV file, create its first analysis session, "
        "and start dataset profiling in the background."
    ),
)
async def create_dataset(
    file: Annotated[UploadFile, File(description="CSV file to upload and analyze.")],
    background_tasks: BackgroundTasks,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
    storage_service: Annotated[DatasetStorageService, Depends(get_storage_service)],
):
    DatasetStorageService.validate_extension(file.filename)

    # Store dataset in database to get ID
    dataset = Dataset(
        original_filename=file.filename,
        storage_path="",
        user_id=current_user.id,
    )
    db.add(dataset)
    await db.commit()
    await db.refresh(dataset)

    # Save the dataset file to storage and validate it
    try:
        path = await storage_service.save(file, dataset.id)
    except (InvalidFileError, MalformedCSVError) as exc:
        await db.delete(dataset)
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except StorageError as exc:
        await db.delete(dataset)
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)
        ) from exc

    dataset.storage_path = str(path)
    session = Session(dataset_id=dataset.id)
    db.add(session)
    await db.commit()
    await db.refresh(dataset)
    await db.refresh(session)

    # Run a background task to profile the dataset and update database
    background_tasks.add_task(
        update_dataset_profile,
        dataset_id=dataset.id,
        storage_path=str(path),
        graph=request.app.state.profiler_graph,
        max_llm_calls=request.app.state.settings.max_profile_llm_calls,
    )

    return {
        "dataset_id": str(dataset.id),
        "session_id": str(session.id),
        "original_filename": dataset.original_filename,
        "storage_path": dataset.storage_path,
    }


@router.post(
    "/{dataset_id}/sessions",
    status_code=status.HTTP_201_CREATED,
    response_model=SessionCreatedResponse,
    summary="Create a session for a dataset",
    description=("Create a session for a dataset owned by the current user."),
)
async def create_session(
    dataset_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    statement = select(Dataset).where(
        Dataset.id == dataset_id,
        Dataset.user_id == current_user.id,
    )
    result = await db.exec(statement)
    dataset = result.one_or_none()

    if dataset is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Dataset not found",
        )

    session = Session(dataset_id=dataset.id)
    db.add(session)
    await db.commit()
    await db.refresh(session)

    return {"session_id": str(session.id)}


@router.get(
    "/",
    response_model=list[str],
    summary="List datasets",
    description="List the filenames of datasets owned by the current user.",
)
async def list_datasets(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    statement = (
        select(Dataset.original_filename)
        .where(Dataset.user_id == current_user.id)
        .order_by(Dataset.created_at.desc())
    )
    result = await db.exec(statement)
    return result.all()
