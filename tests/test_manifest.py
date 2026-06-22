"""Tests for manifest loading, queries, and config generation."""
from __future__ import annotations

import pytest

from eng_mcp_suite.installer import (
    generate_claude_desktop_config,
    generate_pi_agent_config,
)
from eng_mcp_suite.manifest import MCPEntry, MCPInstall, WORKFLOWS, load_manifest


def _make_entry(
    name: str = "test-mcp",
    method: str = "pip",
    package: str = "test-mcp-package",
    server_name: str = "test-mcp",
    status: str = "public",
    install_notes: str | None = None,
) -> MCPEntry:
    return MCPEntry(
        name=name,
        description="Test MCP server",
        categories=["rf"],
        repo="https://example.com/test",
        status=status,
        install=MCPInstall(method=method, package=package, install_notes=install_notes),
        server_name=server_name,
    )


def test_manifest_loads():
    mf = load_manifest()
    assert len(mf.mcps) > 0


def test_manifest_has_lineforge():
    mf = load_manifest()
    e = mf.by_name("lineforge")
    assert e is not None
    assert "rf" in e.categories
    assert e.install.method == "git"
    assert e.install.package == "git+https://github.com/RFingAdam/lineforge.git"


def test_manifest_by_status():
    mf = load_manifest()
    public = mf.public()
    assert len(public) > 0
    assert all(e.status == "public" for e in public)


def test_manifest_by_category():
    mf = load_manifest()
    rf = mf.by_category("rf")
    assert len(rf) > 0
    assert all("rf" in e.categories for e in rf)


@pytest.mark.parametrize("workflow_name", list(WORKFLOWS.keys()))
def test_workflow_members_exist(workflow_name):
    """Every name listed in a workflow must exist in the manifest."""
    mf = load_manifest()
    for member_name in WORKFLOWS[workflow_name]:
        assert mf.by_name(member_name) is not None, (
            f"workflow '{workflow_name}' references unknown MCP '{member_name}'"
        )


def test_all_entries_have_install_method():
    """Every entry must have a valid install method."""
    mf = load_manifest()
    valid_methods = {"pip", "pipx", "npm", "git", "manual"}
    for e in mf.mcps:
        assert e.install.method in valid_methods, (
            f"{e.name}: install.method='{e.install.method}' not in {valid_methods}"
        )


def test_public_entries_are_installable():
    """Public entries with non-manual install methods are claimed installable."""
    mf = load_manifest()
    for e in mf.public():
        if e.install.method != "manual":
            assert e.is_installable


class TestGenerateClaudeDesktopConfig:
    def test_pip_entry(self):
        entry = _make_entry(method="pip", package="some-pkg")
        result = generate_claude_desktop_config([entry])
        assert result == {
            "mcpServers": {
                "test-mcp": {"command": "test-mcp"}
            }
        }

    def test_pipx_entry(self):
        entry = _make_entry(method="pipx", package="some-pkg")
        result = generate_claude_desktop_config([entry])
        assert result["mcpServers"]["test-mcp"] == {"command": "test-mcp"}

    def test_git_entry(self):
        entry = _make_entry(method="git", package="git+https://example.com/repo.git")
        result = generate_claude_desktop_config([entry])
        assert result["mcpServers"]["test-mcp"] == {"command": "test-mcp"}

    def test_npm_entry(self):
        entry = _make_entry(method="npm", package="some-npm-pkg")
        result = generate_claude_desktop_config([entry])
        assert result["mcpServers"]["test-mcp"] == {
            "command": "npx",
            "args": ["-y", "some-npm-pkg"],
        }

    def test_manual_entry(self):
        entry = _make_entry(method="manual", install_notes="See README")
        result = generate_claude_desktop_config([entry])
        assert result["mcpServers"]["test-mcp"]["command"] == "<configure-manually>"

    def test_multiple_entries(self):
        entries = [
            _make_entry(name="a", server_name="a", method="pip"),
            _make_entry(name="b", server_name="b", method="npm", package="b-pkg"),
        ]
        result = generate_claude_desktop_config(entries)
        assert set(result["mcpServers"].keys()) == {"a", "b"}


class TestGeneratePiAgentConfig:
    def test_pip_entry_has_stdio_transport(self):
        entry = _make_entry(method="pip", package="some-pkg")
        result = generate_pi_agent_config([entry])
        server = result["mcpServers"]["test-mcp"]
        assert server["transport"] == "stdio"
        assert server["command"] == "test-mcp"
        assert "args" not in server

    def test_pipx_entry_has_stdio_transport(self):
        entry = _make_entry(method="pipx", package="some-pkg")
        result = generate_pi_agent_config([entry])
        server = result["mcpServers"]["test-mcp"]
        assert server["transport"] == "stdio"
        assert server["command"] == "test-mcp"

    def test_git_entry_has_stdio_transport(self):
        entry = _make_entry(method="git", package="git+https://example.com/repo.git")
        result = generate_pi_agent_config([entry])
        server = result["mcpServers"]["test-mcp"]
        assert server["transport"] == "stdio"
        assert server["command"] == "test-mcp"

    def test_npm_entry_has_npx_args(self):
        entry = _make_entry(method="npm", package="some-npm-pkg")
        result = generate_pi_agent_config([entry])
        server = result["mcpServers"]["test-mcp"]
        assert server["transport"] == "stdio"
        assert server["command"] == "npx"
        assert server["args"] == ["-y", "some-npm-pkg"]

    def test_manual_entry_placeholder(self):
        entry = _make_entry(method="manual", install_notes="Build from source")
        result = generate_pi_agent_config([entry])
        server = result["mcpServers"]["test-mcp"]
        assert server["transport"] == "stdio"
        assert server["command"] == "<configure-manually>"

    def test_output_shape_matches_pi_mcp_extension(self):
        """Verify the full output shape matches pi-mcp-extension format."""
        entry = _make_entry(name="lineforge", server_name="lineforge", method="git")
        result = generate_pi_agent_config([entry])
        assert "mcpServers" in result
        assert "lineforge" in result["mcpServers"]
        # Must have transport field (pi extension requirement)
        assert "transport" in result["mcpServers"]["lineforge"]
        # Must NOT have bare command without transport (claude-desktop style)
        srv = result["mcpServers"]["lineforge"]
        assert set(srv.keys()) == {"transport", "command"}

    def test_multiple_entries(self):
        entries = [
            _make_entry(name="a", server_name="a", method="pip"),
            _make_entry(name="b", server_name="b", method="npm", package="b-pkg"),
        ]
        result = generate_pi_agent_config(entries)
        assert set(result["mcpServers"].keys()) == {"a", "b"}
        for srv in result["mcpServers"].values():
            assert srv["transport"] == "stdio"
