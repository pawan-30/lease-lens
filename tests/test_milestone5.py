"""Integration tests for Milestone 5: FastMCP stdio server, resources, prompts, and skills."""

import asyncio
import json
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

REPO_ROOT = Path(__file__).resolve().parent.parent


async def _exercise_mcp_server(db_path: Path) -> None:
    server_params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "lease_lens.mcp_server"],
        cwd=str(REPO_ROOT),
    )
    async with stdio_client(server_params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()

            tools_resp = await session.list_tools()
            tool_names = {t.name for t in tools_resp.tools}
            assert {
                "inspect_pdf",
                "analyze_lease",
                "list_analyzed_leases",
                "get_high_risk_leases",
                "run_golden_eval",
            }.issubset(tool_names)

            resources_resp = await session.list_resources()
            resource_uris = {str(r.uri) for r in resources_resp.resources}
            assert "leaselens://schema/extraction" in resource_uris
            assert "leaselens://benchmarks/latest" in resource_uris

            prompts_resp = await session.list_prompts()
            prompt_names = {p.name for p in prompts_resp.prompts}
            assert "executive_lease_brief" in prompt_names

            # 1. inspect_pdf tool
            inspect_res = await session.call_tool(
                "inspect_pdf",
                arguments={"pdf_path": "data/sample_leases/01_standard_office_lease.pdf"},
            )
            inspect_data = json.loads(inspect_res.content[0].text)
            assert inspect_data["page_count"] == 3
            assert inspect_data["needs_ocr_pages"] == []

            # 2. analyze_lease + get_high_risk_leases tools
            analyze_res = await session.call_tool(
                "analyze_lease",
                arguments={
                    "pdf_path": "data/sample_leases/02_retail_lease_uncapped_cam.pdf",
                    "provider": "mock",
                    "db_path": str(db_path),
                },
            )
            analyze_data = json.loads(analyze_res.content[0].text)
            assert analyze_data["audit"]["needs_human_review"] is True

            list_res = await session.call_tool(
                "list_analyzed_leases",
                arguments={"db_path": str(db_path)},
            )
            list_data = json.loads(list_res.content[0].text)
            assert list_data["count"] == 1

            risk_res = await session.call_tool(
                "get_high_risk_leases",
                arguments={"db_path": str(db_path)},
            )
            risk_data = json.loads(risk_res.content[0].text)
            assert risk_data["count"] >= 1
            assert any(
                item["file_name"] == "02_retail_lease_uncapped_cam.pdf"
                for item in risk_data["leases"]
            )

            # 3. Resource read
            schema_res = await session.read_resource("leaselens://schema/extraction")
            schema_text = schema_res.contents[0].text
            assert "LeaseExtraction" in schema_text
            assert "base_monthly_rent_usd" in schema_text

            # 4. Prompt fetch
            prompt_res = await session.get_prompt(
                "executive_lease_brief",
                arguments={"file_name": "02_retail_lease_uncapped_cam.pdf"},
            )
            assert "02_retail_lease_uncapped_cam.pdf" in prompt_res.messages[0].content.text


def test_mcp_server_stdio_roundtrip(tmp_path: Path) -> None:
    asyncio.run(_exercise_mcp_server(tmp_path / "mcp_test.db"))


def test_agent_harness_files_and_skills_valid() -> None:
    agents_md = REPO_ROOT / "AGENTS.md"
    claude_md = REPO_ROOT / "CLAUDE.md"
    mcp_cfg = REPO_ROOT / "mcp_config.example.json"
    assert agents_md.exists() and "Engineering Invariants" in agents_md.read_text(encoding="utf-8")
    assert claude_md.exists() and "AGENTS.md" in claude_md.read_text(encoding="utf-8")

    cfg_data = json.loads(mcp_cfg.read_text(encoding="utf-8"))
    assert "lease-lens" in cfg_data["mcpServers"]

    for skill_name in ("add-audit-rule", "run-lease-evals"):
        skill_file = REPO_ROOT / ".agents" / "skills" / skill_name / "SKILL.md"
        assert skill_file.exists(), f"Missing skill file: {skill_file}"
        text = skill_file.read_text(encoding="utf-8")
        assert text.startswith("---\n")
        assert f"name: {skill_name}" in text
        assert "description:" in text
