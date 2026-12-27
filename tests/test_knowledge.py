from pathlib import Path

import pytest

from opensky.knowledge import INDEX, KnowledgeBase


def test_knowledge_base_bootstraps_compact_index_and_linked_pages(tmp_path):
    knowledge = KnowledgeBase(tmp_path / ".opensky" / "knowledge")

    context = knowledge.context()

    assert (knowledge.root / "index.md").read_text(encoding="utf-8") == INDEX
    assert "[Projects](projects.md)" in context
    assert "# Projects" in context
    assert "routine recoverable terminal changes" in context


def test_knowledge_writes_keep_a_recovery_copy_and_update_context(tmp_path):
    knowledge = KnowledgeBase(tmp_path / "knowledge")
    knowledge.ensure()
    old = knowledge.read("projects.md")
    new = "# Projects\n\nCurrent project: Atlas.\n"

    knowledge.write("projects.md", new)

    assert knowledge.read("projects.md") == new
    assert (knowledge.root / "projects.md.bak").read_text(encoding="utf-8") == old
    assert "Current project: Atlas." in knowledge.context()


def test_context_includes_matching_pages_and_general_preferences_only(tmp_path):
    knowledge = KnowledgeBase(tmp_path / "knowledge")
    knowledge.write("projects.md", "# Projects\n\nThe Atlas desktop project uses Electron.\n")
    knowledge.write("tools.md", "# Tools\n\nThe calendar utility uses CalDAV.\n")

    context = knowledge.context("Update the Atlas desktop project")

    assert "The Atlas desktop project uses Electron." in context
    assert "routine recoverable terminal changes" in context  # general preferences stay available
    assert "The calendar utility uses CalDAV." not in context
    assert "[Tools](tools.md)" in context  # the compact index still points to omitted pages


def test_remember_appends_confirmed_facts_with_source_and_deduplicates(tmp_path):
    knowledge = KnowledgeBase(tmp_path / "knowledge")

    first = knowledge.remember("preference", "Prefers concise status updates.", "user_stated", "The user asked for a shorter update.")
    second = knowledge.remember("preference", "Prefers concise status updates.", "user_stated", "The user repeated the preference.")

    assert first.startswith("Saved a confirmed")
    assert "already contains" in second
    saved = knowledge.read("preferences.md")
    assert saved.count("Prefers concise status updates.") == 1
    assert "[source: user-stated]" in saved


@pytest.mark.parametrize("fact", [
    "The account password is hunter2.",
    "The API key: sk-1234567890abcdefghijklmnop",
    "The user's email is person@example.com.",
    "The user has a medication for a diagnosis.",
    "The user is currently organizing a project.",
    "This task is waiting for approval.",
])
def test_remember_rejects_secrets_sensitive_details_and_transient_state(tmp_path, fact):
    knowledge = KnowledgeBase(tmp_path / "knowledge")

    with pytest.raises(ValueError):
        knowledge.remember("other", fact, "user_stated", "The user said this during the task.")

    assert fact not in knowledge.context()


def test_direct_knowledge_write_also_rejects_credential_values(tmp_path):
    knowledge = KnowledgeBase(tmp_path / "knowledge")

    with pytest.raises(ValueError, match="secret or credential"):
        knowledge.write("tools.md", "# Tools\n\nThe api key is sk-1234567890abcdefghijklmnop\n")


def test_existing_unsafe_notes_are_not_given_to_the_model_or_kept_in_backups(tmp_path):
    knowledge = KnowledgeBase(tmp_path / "knowledge")
    knowledge.ensure()
    page = knowledge.root / "projects.md"
    page.write_text("# Projects\n\nThe api key is sk-1234567890abcdefghijklmnop\n", encoding="utf-8")

    with pytest.raises(ValueError, match="not safe to share"):
        knowledge.read("projects.md")
    assert "sk-1234567890" not in knowledge.context()

    knowledge.write("projects.md", "# Projects\n\nThe Atlas project uses Electron.\n")
    assert not (knowledge.root / "projects.md.bak").exists()


def test_knowledge_terminal_has_only_list_read_and_scoped_write_operations(tmp_path):
    knowledge = KnowledgeBase(tmp_path / "knowledge")

    assert "index.md" in knowledge.terminal_command(["list"])
    assert "# OpenSky knowledge" in knowledge.terminal_command(["read", "index.md"])
    assert knowledge.terminal_command_is_safe(["write", "tools.md", "# Tools\n\nUpdated.\n"])
    assert not knowledge.terminal_command_is_safe(["write", "../outside.md", "bad"])
    with pytest.raises(ValueError):
        knowledge.terminal_command(["delete", "projects.md"])


def test_knowledge_refuses_a_symlink_page(tmp_path):
    knowledge = KnowledgeBase(tmp_path / "knowledge")
    knowledge.ensure()
    link = knowledge.root / "private.md"
    link.symlink_to(Path(tmp_path / "outside.md"))

    with pytest.raises(ValueError, match="regular file"):
        knowledge.write("private.md", "# nope\n")
