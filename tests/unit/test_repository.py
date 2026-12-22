from kanji_renderer.db import init_db
from kanji_renderer.images import validate_image
from kanji_renderer.repository import messages, projects, renders
from tests.fakes import JPEG, PNG


def _image(data=PNG):
    return validate_image(data, 10_000)


def test_project_lifecycle(conn):
    first = projects.create_project(conn)
    second = projects.create_project(conn)
    project = projects.get_project(conn, first)
    assert project["name"] == projects.DEFAULT_NAME
    assert project["name_source"] == "default"
    assert project["has_render"] is False
    assert [p["id"] for p in projects.list_projects(conn)] == [second, first]

    assert projects.rename_project(conn, first, "Renamed")
    assert projects.get_project(conn, first)["name_source"] == "user"
    assert not projects.needs_name(conn, first)
    assert projects.needs_name(conn, second)

    assert projects.delete_project(conn, first)
    assert projects.get_project(conn, first) is None
    assert not projects.delete_project(conn, first)
    assert not projects.rename_project(conn, first, "x")
    assert not projects.needs_name(conn, first)


def test_init_db_updates_old_placeholder_names(conn, settings):
    old = conn.execute("INSERT INTO projects (name) VALUES ('New project')").lastrowid
    user = projects.create_project(conn)
    projects.rename_project(conn, user, "New project")
    conn.commit()
    init_db(settings.db_path)
    assert projects.get_project(conn, old)["name"] == projects.DEFAULT_NAME
    assert projects.get_project(conn, user)["name"] == "New project"  # a user's name is never changed
    assert projects.update_placeholder_names(conn) == 0


def test_images_are_scoped_to_their_project(conn):
    project_a = projects.create_project(conn)
    project_b = projects.create_project(conn)
    image_id = renders.add_image(conn, project_a, _image())
    assert renders.get_image(conn, project_a, image_id).data == PNG
    assert renders.get_image(conn, project_b, image_id) is None


def test_set_render_replaces_and_deletes_previous_image(conn):
    project_id = projects.create_project(conn)
    old_image = renders.add_image(conn, project_id, _image())
    renders.set_render(conn, project_id, old_image, {"status": "no_kanji"})
    assert projects.get_project(conn, project_id)["has_render"] is True

    new_image = renders.add_image(conn, project_id, _image(JPEG))
    renders.set_render(conn, project_id, new_image, {"status": "kanji"})
    assert renders.get_render(conn, project_id) == {
        "image_id": new_image,
        "sha256": _image(JPEG).sha256,
        "result": {"status": "kanji"},
    }
    assert renders.get_image(conn, project_id, old_image) is None
    assert conn.execute("SELECT COUNT(*) FROM renders").fetchone()[0] == 1


def test_messages_with_attachments_and_limit(conn):
    project_id = projects.create_project(conn)
    image_ids = [renders.add_image(conn, project_id, _image()), renders.add_image(conn, project_id, _image(JPEG))]
    first = messages.add_message(conn, project_id, "user", "Question", image_ids)
    messages.add_message(conn, project_id, "assistant", "Answer")
    third = messages.add_message(conn, project_id, "user", "Follow-up")

    history = messages.list_messages(conn, project_id)
    assert [m["content"] for m in history] == ["Question", "Answer", "Follow-up"]
    assert history[0]["image_ids"] == image_ids
    assert history[1]["image_ids"] == []
    assert [m["id"] for m in messages.list_messages(conn, project_id, limit=1)] == [third]
    assert messages.get_message(conn, project_id, first)["image_ids"] == image_ids
    assert messages.get_message(conn, project_id + 1, first) is None
    assert messages.list_messages(conn, project_id + 1) == []


def test_delete_project_cascades(conn):
    project_id = projects.create_project(conn)
    image_id = renders.add_image(conn, project_id, _image())
    renders.set_render(conn, project_id, image_id, {"status": "no_kanji"})
    messages.add_message(conn, project_id, "user", "Hi", [image_id])
    projects.delete_project(conn, project_id)
    for table in ("images", "renders", "messages", "message_images"):
        assert conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0  # noqa: S608 - test constant
