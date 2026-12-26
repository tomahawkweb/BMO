from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session

from bmo.db import Conversation, Message, SchemaMeta, init_db, new_id, ping, utcnow


def test_database_roundtrip_and_safe_journal(tmp_path: Path) -> None:
    engine = init_db(tmp_path / "database" / "bmo.db")
    ping(engine)
    now = utcnow()
    conversation_id = new_id()
    with Session(engine) as session:
        version = session.get(SchemaMeta, "schema_version")
        assert version is not None
        assert version.value == "1"
        session.add(
            Conversation(
                id=conversation_id,
                title="Morning",
                created_at=now,
                updated_at=now,
            )
        )
        session.add(
            Message(
                id=new_id(),
                conversation_id=conversation_id,
                role="assistant",
                content="Good morning, Daniel.",
                created_at=now,
            )
        )
        session.commit()
        stored = session.get(Conversation, conversation_id)
        assert stored is not None
        assert stored.title == "Morning"

    with engine.connect() as connection:
        journal = connection.execute(text("PRAGMA journal_mode")).scalar()
        sync = connection.execute(text("PRAGMA synchronous")).scalar()
        foreign_keys = connection.execute(text("PRAGMA foreign_keys")).scalar()
    assert str(journal).lower() == "delete"
    assert int(sync) == 2
    assert int(foreign_keys) == 1
    engine.dispose()
