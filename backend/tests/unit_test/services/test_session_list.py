from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest

from app.services.sessions import list_user_sessions


@pytest.mark.asyncio
async def test_list_user_sessions_returns_query_results():
    user_id = uuid4()
    rows = [(Mock(), Mock()), (Mock(), Mock())]
    result = Mock()
    result.all.return_value = rows
    db = Mock()
    db.exec = AsyncMock(return_value=result)

    sessions = await list_user_sessions(db, user_id=user_id)

    assert sessions == rows
    db.exec.assert_awaited_once()
