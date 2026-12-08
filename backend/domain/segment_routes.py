from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from domain import capture, lessons, store
from domain.contracts import AcceptIn, CardIn, DensityIn, SegmentIn, TicksIn

router = APIRouter(prefix="/segments", tags=["Synthetic segment workflow"])


@router.post("", status_code=201)
def start(body: SegmentIn, user=Depends(allow("operator"))):
    with transaction() as conn:
        return capture.open_segment(conn, body, user["id"])


@router.get("/{segment_id}")
def detail(segment_id: int, _user=Depends(allow())):
    with transaction() as conn:
        return store.detail(conn, segment_id)


@router.post("/{segment_id}/ticks", status_code=201)
def record(segment_id: int, body: TicksIn, _user=Depends(allow("operator"))):
    with transaction() as conn:
        return capture.append(conn, store.segment(conn, segment_id, lock=True), body)


@router.post("/{segment_id}/seal", status_code=202)
def seal(segment_id: int, _user=Depends(allow("operator"))):
    with transaction() as conn:
        return capture.seal(conn, store.segment(conn, segment_id, lock=True))


@router.post("/{segment_id}/density", status_code=202)
def backfill_density(segment_id: int, body: DensityIn, _user=Depends(allow("operator"))):
    with transaction() as conn:
        return capture.register_density(conn, store.segment(conn, segment_id, lock=True), body)


@router.post("/{segment_id}/retry", status_code=202)
def retry(segment_id: int, _user=Depends(allow("operator"))):
    with transaction() as conn:
        return capture.retry_decoding(conn, store.segment(conn, segment_id, lock=True))


@router.get("/{segment_id}/sla")
def sla(segment_id: int, _user=Depends(allow())):
    with transaction() as conn:
        return store.segment_sla(conn, segment_id)


@router.post("/{segment_id}/lesson", status_code=201)
def assign(segment_id: int, body: CardIn, user=Depends(allow("operator"))):
    with transaction() as conn:
        return lessons.assign(conn, store.segment(conn, segment_id, lock=True), body, user["id"])


@router.post("/{segment_id}/acknowledge")
def accept(segment_id: int, body: AcceptIn, user=Depends(allow("admin"))):
    with transaction() as conn:
        return lessons.accept(conn, store.segment(conn, segment_id, lock=True), body.note, user["id"])
