from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from domain import store

router = APIRouter(prefix="/groups", tags=["Anonymous groups"])


@router.get("/{code}")
def detail(code: str, _user=Depends(allow())):
    with transaction() as conn:
        crew = store.group(conn, code)
        crew["segments"] = conn.execute(
            "SELECT id,reference,state,sample_count FROM rowing_segments WHERE crew_code=%s ORDER BY id DESC LIMIT 50",
            (code,),
        ).fetchall()
        return crew
