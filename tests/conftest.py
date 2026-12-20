import os
import re
import shutil
import tempfile
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, make_url, text

PROJECT_ROOT = Path(__file__).resolve().parent.parent

TEST_DB_NAME = os.environ.get("TEST_DB_NAME", "crm_whatsapp_test")
if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", TEST_DB_NAME):
    raise RuntimeError(f"Invalid TEST_DB_NAME: {TEST_DB_NAME!r}")

TEST_MEDIA_PARENT = Path(tempfile.mkdtemp(prefix="crm-whatsapp-tests-"))
TEST_MEDIA_ROOT = TEST_MEDIA_PARENT / "media"

os.environ["DB_NAME"] = TEST_DB_NAME
os.environ["DB_ECHO"] = "False"
os.environ["MEDIA_ROOT"] = str(TEST_MEDIA_ROOT)
for key, value in {
    "WHATSAPP_PHONE_ID": "test-phone-id",
    "WHATSAPP_TOKEN": "test-token",
    "WHATSAPP_VERIFY_TOKEN": "test-verify-token",
    "WHATSAPP_APP_ID": "test-app-id",
    "WHATSAPP_APP_SECRET": "test-app-secret",
    "WHATSAPP_CALLBACK_URL": "http://test.local/callback",
}.items():
    os.environ.setdefault(key, value)

from app.core.settings import settings  # noqa: E402
from app.db.database import engine  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def prepare_database():
    url = make_url(settings.database_url)
    admin_engine = create_engine(
        url.set(database="postgres"),
        isolation_level="AUTOCOMMIT",
    )
    with admin_engine.connect() as connection:
        connection.execute(
            text(f'DROP DATABASE IF EXISTS "{TEST_DB_NAME}" WITH (FORCE)')
        )
        connection.execute(text(f'CREATE DATABASE "{TEST_DB_NAME}"'))
    admin_engine.dispose()

    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(PROJECT_ROOT / "alembic"))
    command.upgrade(config, "head")

    yield
    shutil.rmtree(TEST_MEDIA_PARENT, ignore_errors=True)


@pytest.fixture(autouse=True)
async def reset_database_and_media(prepare_database):
    TEST_MEDIA_ROOT.mkdir(parents=True, exist_ok=True)
    for path in TEST_MEDIA_ROOT.rglob("*"):
        if path.is_file():
            path.unlink()
    async with engine.begin() as connection:
        await connection.execute(
            text(
                "TRUNCATE TABLE media_files, messages, conversations, contacts "
                "RESTART IDENTITY CASCADE"
            )
        )
    yield
