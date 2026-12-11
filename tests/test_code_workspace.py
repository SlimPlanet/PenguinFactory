from pathlib import Path

import pytest

from penguin_factory.agents.copilot_worker import FileContent, FileName, Workspace, route_body


def test_code_agent_can_edit_only_checkout_sources(tmp_path: Path) -> None:
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    (checkout / "README.md").write_text("Calculator contract")
    workspace = Workspace(checkout, budget=10)
    assert workspace.read(FileName(path="README.md")) == "Calculator contract"
    assert workspace.write(FileContent(path="src/addition.py", content="value = 1")) == "src/addition.py"
    assert workspace.read(FileName(path="src/addition.py")) == "value = 1"
    with pytest.raises(ValueError):
        workspace.write(FileContent(path="tests/test_calculator.py", content=""))
    with pytest.raises(ValueError):
        workspace.read(FileName(path="../private"))
    (tmp_path / "private").write_text("outside checkout")
    (checkout / "src/link").symlink_to(tmp_path / "private")
    with pytest.raises(ValueError):
        workspace.read(FileName(path="src/link"))


def test_code_tools_use_an_explicit_budget(tmp_path: Path) -> None:
    workspace = Workspace(tmp_path, budget=1)
    assert workspace.files() == []
    with pytest.raises(RuntimeError, match="budget"):
        workspace.files()


def test_route_body_can_recover_a_repeated_signature_from_the_model() -> None:
    assert route_body('```python\ndef calculate_value():\n    return "sample"\n```') == "    return 'sample'"
