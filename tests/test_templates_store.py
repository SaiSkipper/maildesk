import pytest

from maildesk.settings import Settings, load_settings, save_settings
from maildesk.store import read_json
from maildesk.templates import Template, TemplateError, TemplateStore


def test_save_reload_duplicate_delete(tmp_path):
    path = tmp_path / "templates.json"
    store = TemplateStore(path)
    t = store.save(Template("Monthly offer", "Offer for {name}", "<p>Hi</p>", ["C:/files/offer.pdf"]))
    assert t.id and t.updated
    copy = store.duplicate(t.id)
    assert copy.name == "Monthly offer (2)"
    assert store.duplicate(t.id).name == "Monthly offer (3)"

    again = TemplateStore(path)
    assert [x.name for x in again.all()] == ["Monthly offer", "Monthly offer (2)", "Monthly offer (3)"]
    assert again.get(t.id).attachments == ["C:/files/offer.pdf"]
    again.delete(copy.id)
    assert len(TemplateStore(path).all()) == 2


def test_rules(tmp_path):
    store = TemplateStore(tmp_path / "t.json")
    store.save(Template("Welcome"))
    with pytest.raises(TemplateError, match="name"):
        store.save(Template("   "))
    with pytest.raises(TemplateError, match="already"):
        store.save(Template("WELCOME"))
    with pytest.raises(TemplateError, match="subject"):
        store.save(Template("Long", subject="x" * 251))


def test_broken_file_is_kept_aside(tmp_path):
    path = tmp_path / "templates.json"
    path.write_text("{not json", encoding="utf-8")
    assert TemplateStore(path).all() == []
    assert (tmp_path / "templates.json.broken").exists()
    assert read_json(path, "default") == "default"


def test_settings_are_clamped(tmp_path):
    path = tmp_path / "settings.json"
    save_settings(path, Settings(pause_seconds=-3, daily_limit=0, theme="neon", language="fr"))
    s = load_settings(path)
    assert (s.pause_seconds, s.daily_limit, s.theme, s.language) == (0.0, 1, "light", "en")


def test_duplicate_a_long_name_twice(tmp_path):
    store = TemplateStore(tmp_path / "templates.json")
    first = store.save(Template("x" * 80))
    assert len({store.duplicate(first.id).name, store.duplicate(first.id).name, first.name}) == 3
