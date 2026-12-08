from fastapi import APIRouter, Depends, Query

from core.access import allow
from core.db import transaction
from domain import store

router = APIRouter(prefix="/groups", tags=["Anonymous groups"])


@router.get("/{code}")
def detail(code: str, _user=Depends(allow())):
    with transaction() as conn:
        crew = store.group(conn, code)
        crew["segments"] = conn.execute(
            "SELECT id,reference,state,sample_count,bench_code,sampling_density "
            "FROM rowing_segments WHERE crew_code=%s ORDER BY id DESC LIMIT 50",
            (code,),
        ).fetchall()
        return crew


@router.get("/{code}/sla")
def sla(code: str, limit: int = Query(60, ge=1, le=200), _user=Depends(allow())):
    """收班前核对：本组最近一批段的封段→结果回查 SLA（95% ≤ 3000ms）。"""
    with transaction() as conn:
        store.group(conn, code)
        summary = store.sla_summary(conn, limit=limit)
        summary["crew_code"] = code
        return summary
