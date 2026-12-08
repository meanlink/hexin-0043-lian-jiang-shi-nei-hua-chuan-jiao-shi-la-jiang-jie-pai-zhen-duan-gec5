from core.errors import DomainError
from domain.analysis import run as analyze


def run(conn, kind, payload):
    if kind == "decode_synthetic_rowing":
        return analyze(conn, payload["segment_id"])
    raise DomainError(400, "Unknown worker calculation")
