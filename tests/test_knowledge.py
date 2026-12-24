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
