import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

# 单元/集成测试不连接真实 Postgres/Redis，注入占位配置以通过 core.config 校验。
os.environ.setdefault("DATABASE_URL", "postgresql://test:test@localhost:5432/test")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
os.environ.setdefault("PROJECT_ID", "rowing-test")
os.environ.setdefault("JWT_SECRET", "test-secret-key-at-least-32-characters-long-xx")
os.environ.setdefault("SEED_DEMO", "false")
