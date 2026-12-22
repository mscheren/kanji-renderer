import sqlite3

import pytest

from kanji_renderer.db import connect, init_db
from kanji_renderer.images import validate_image
from kanji_renderer.repository import analyses, messages, renders
from tests.conftest import FIXTURES
from tests.fakes import JPEG, PNG


def _image(data=PNG):
    return validate_image(data, 10_000)


def test_analysis_lifecycle(conn):
    first = analyses.create_analysis(conn)
    second = analyses.create_analysis(conn)
    analysis = analyses.get_analysis(conn, first)
    assert analysis["name"] == analyses.DEFAULT_NAME
    assert analysis["name_source"] == "default"
    assert analysis["has_render"] is False
    assert [p["id"] for p in analyses.list_analyses(conn)] == [second, first]

    assert analyses.rename_analysis(conn, first, "Renamed")
    assert analyses.get_analysis(conn, first)["name_source"] == "user"
    assert not analyses.needs_name(conn, first)
    assert analyses.needs_name(conn, second)

    assert analyses.delete_analysis(conn, first)
    assert analyses.get_analysis(conn, first) is None
    assert not analyses.delete_analysis(conn, first)
    assert not analyses.rename_analysis(conn, first, "x")
    assert not analyses.needs_name(conn, first)


def test_init_db_updates_old_placeholder_names(conn, settings):
    old = conn.execute("INSERT INTO analyses (name) VALUES ('New analysis')").lastrowid
    user = analyses.create_analysis(conn)
    analyses.rename_analysis(conn, user, "New analysis")
    conn.commit()
    init_db(settings.db_path)
    assert analyses.get_analysis(conn, old)["name"] == analyses.DEFAULT_NAME
    assert analyses.get_analysis(conn, user)["name"] == "New analysis"  # a user's name is never changed
    assert analyses.update_placeholder_names(conn) == 0


def test_images_are_scoped_to_their_analysis(conn):
    analysis_a = analyses.create_analysis(conn)
    analysis_b = analyses.create_analysis(conn)
    image_id = renders.add_image(conn, analysis_a, _image())
    assert renders.get_image(conn, analysis_a, image_id).data == PNG
    assert renders.get_image(conn, analysis_b, image_id) is None


def test_set_render_replaces_and_deletes_previous_image(conn):
    analysis_id = analyses.create_analysis(conn)
    old_image = renders.add_image(conn, analysis_id, _image())
    renders.set_render(conn, analysis_id, old_image, {"status": "no_kanji"})
    assert analyses.get_analysis(conn, analysis_id)["has_render"] is True

    new_image = renders.add_image(conn, analysis_id, _image(JPEG))
    renders.set_render(conn, analysis_id, new_image, {"status": "kanji"})
    assert renders.get_render(conn, analysis_id) == {
        "image_id": new_image,
        "sha256": _image(JPEG).sha256,
        "result": {"status": "kanji"},
    }
    assert renders.get_image(conn, analysis_id, old_image) is None
    assert conn.execute("SELECT COUNT(*) FROM renders").fetchone()[0] == 1


def test_messages_with_attachments_and_limit(conn):
    analysis_id = analyses.create_analysis(conn)
    image_ids = [renders.add_image(conn, analysis_id, _image()), renders.add_image(conn, analysis_id, _image(JPEG))]
    first = messages.add_message(conn, analysis_id, "user", "Question", image_ids)
    messages.add_message(conn, analysis_id, "assistant", "Answer")
    third = messages.add_message(conn, analysis_id, "user", "Follow-up")

    history = messages.list_messages(conn, analysis_id)
    assert [m["content"] for m in history] == ["Question", "Answer", "Follow-up"]
    assert history[0]["image_ids"] == image_ids
    assert history[1]["image_ids"] == []
    assert [m["id"] for m in messages.list_messages(conn, analysis_id, limit=1)] == [third]
    assert messages.get_message(conn, analysis_id, first)["image_ids"] == image_ids
    assert messages.get_message(conn, analysis_id + 1, first) is None
    assert messages.list_messages(conn, analysis_id + 1) == []


def test_delete_analysis_cascades(conn):
    analysis_id = analyses.create_analysis(conn)
    image_id = renders.add_image(conn, analysis_id, _image())
    renders.set_render(conn, analysis_id, image_id, {"status": "no_kanji"})
    messages.add_message(conn, analysis_id, "user", "Hi", [image_id])
    analyses.delete_analysis(conn, analysis_id)
    for table in ("images", "renders", "messages", "message_images"):
        assert conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0  # noqa: S608 - test constant


def test_init_db_migrates_projects_database(tmp_path):
    db_path = tmp_path / "old.db"
    old = connect(db_path)
    old.executescript((FIXTURES / "schema_projects.sql").read_text(encoding="utf-8"))
    old.executescript(
        """
        CREATE TABLE analyses (sha256 TEXT PRIMARY KEY, result TEXT NOT NULL);  -- old recognition cache
        INSERT INTO projects (id, name) VALUES (1, 'New project');
        INSERT INTO projects (id, name, name_source) VALUES (2, 'Mine', 'user');
        INSERT INTO images (id, project_id, sha256, mime, data) VALUES (10, 2, 'abc', 'image/png', x'00');
        INSERT INTO renders (project_id, image_id, result) VALUES (2, 10, '{"status": "no_kanji"}');
        INSERT INTO messages (id, project_id, role, content) VALUES (20, 2, 'user', 'Hi');
        INSERT INTO message_images (message_id, image_id, position) VALUES (20, 10, 0);
        """
    )
    old.close()

    init_db(db_path)
    init_db(db_path)  # idempotent

    conn = connect(db_path)
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type IN ('table', 'view')")}
    assert "projects" not in tables
    assert "project_list" not in tables
    assert [a["name"] for a in analyses.list_analyses(conn)] == ["Mine", analyses.DEFAULT_NAME]
    assert renders.get_render(conn, 2)["result"] == {"status": "no_kanji"}
    assert messages.list_messages(conn, 2)[0]["image_ids"] == [10]
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    assert analyses.delete_analysis(conn, 2)  # foreign keys follow the renamed table: the delete cascades
    assert conn.execute("SELECT COUNT(*) FROM images").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0] == 0
    conn.close()


def test_failed_migration_leaves_database_unchanged(tmp_path):
    db_path = tmp_path / "broken.db"
    old = connect(db_path)
    # no messages table: the last RENAME COLUMN fails
    old.executescript(
        "CREATE TABLE projects (id INTEGER PRIMARY KEY, name TEXT NOT NULL);"
        "CREATE TABLE images (id INTEGER PRIMARY KEY, project_id INTEGER);"
        "CREATE TABLE renders (project_id INTEGER PRIMARY KEY);"
        "INSERT INTO projects (id, name) VALUES (1, 'Kept');"
    )
    old.close()
    with pytest.raises(sqlite3.OperationalError):
        init_db(db_path)
    conn = connect(db_path)
    assert conn.execute("SELECT name FROM projects").fetchone()[0] == "Kept"
    assert conn.execute("SELECT COUNT(*) FROM pragma_table_info('images') WHERE name = 'project_id'").fetchone()[0]
    conn.close()
