import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "ViralFactChecker.ipynb"


class MissingUserData:
    @staticmethod
    def get(key):
        return None


def load_agent_definitions():
    notebook = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    cells_by_id = {cell.get("id"): cell for cell in notebook["cells"]}
    selected_ids = [
        "cba705c4a2d20f96",
        "state-contracts",
        "factcheck-tools",
        "agent-models",
        "research-nodes",
    ]

    google_module = types.ModuleType("google")
    colab_module = types.ModuleType("google.colab")
    colab_module.userdata = MissingUserData()
    google_module.colab = colab_module

    namespace = {"__name__": "viral_fact_checker_test"}
    previous_directory = Path.cwd()
    with tempfile.TemporaryDirectory() as temporary_directory:
        Path(temporary_directory, ".env").write_text(
            "OPENAI_API_KEY=test-key\n", encoding="utf-8"
        )
        try:
            os.chdir(temporary_directory)
            with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"}):
                with patch.dict(
                    sys.modules,
                    {"google": google_module, "google.colab": colab_module},
                ):
                    for cell_id in selected_ids:
                        source = "".join(cells_by_id[cell_id]["source"])
                        exec(compile(source, f"notebook:{cell_id}", "exec"), namespace)
        finally:
            os.chdir(previous_directory)
    return namespace, cells_by_id


class NotebookAgentTests(unittest.TestCase):
    def test_research_and_verification_are_distinct_compiled_agents_with_tools(self):
        namespace, cells_by_id = load_agent_definitions()

        research_agent = namespace["research_agent"]
        verification_agent = namespace["verification_agent"]
        self.assertIsNot(research_agent, verification_agent)
        self.assertIn("tools", research_agent.nodes)
        self.assertIn("tools", verification_agent.nodes)

        node_source = "".join(cells_by_id["research-nodes"]["source"])
        self.assertIn("research_agent.invoke", node_source)
        self.assertIn("verification_agent.invoke", node_source)

    def test_outer_workflow_nodes_invoke_agents_and_use_structured_results(self):
        namespace, _ = load_agent_definitions()

        class FakeAgent:
            def __init__(self, structured_response, tool_name, tool_call_count):
                self.structured_response = structured_response
                self.tool_name = tool_name
                self.tool_call_count = tool_call_count
                self.calls = []

            def invoke(self, state):
                self.calls.append(state)
                tool_messages = [
                    namespace["ToolMessage"](
                        content="{}",
                        name=self.tool_name,
                        tool_call_id=f"call-{index}",
                    )
                    for index in range(self.tool_call_count)
                ]
                return {
                    "messages": tool_messages,
                    "structured_response": self.structured_response,
                }

        research_result = namespace["ResearchAgentResult"](
            search_queries=["query one", "query two", "query three"],
            research_focus="Collect independent evidence.",
            evidence=[
                namespace["EvidenceRecord"](
                    title="Primary source",
                    url="https://example.gov/evidence/",
                    snippet="A sufficiently detailed evidence snippet for the test.",
                    query="query one",
                    position=1,
                )
            ],
        )
        research_spy = FakeAgent(research_result, "search_web", 3)
        namespace["research_agent"] = research_spy
        research_state = {
            "normalized_claim": "A test claim",
            "domain": "testing",
            "search_queries": ["old one", "old two", "old three"],
            "human_feedback": "",
        }
        researched = namespace["research_claim"](research_state)

        self.assertEqual(len(research_spy.calls), 1)
        self.assertEqual(researched["search_queries"], research_result.search_queries)
        self.assertEqual(researched["evidence"][0]["url"], "https://example.gov/evidence")
        self.assertIn("used search_web 3 time(s)", researched["messages"][0].content)

        verification_result = namespace["VerificationAgentResult"](
            verdict="Supported",
            confidence="High",
            reasoning="The supplied primary evidence supports the claim.",
            supporting_urls=["https://example.gov/evidence"],
            contradicting_urls=[],
            limitations=[],
            credibility=[
                namespace["CredibilityAssessment"](
                    url="https://example.gov/evidence",
                    hostname="example.gov",
                    score=8,
                    rating="High",
                    reasons=["Governmental source"],
                )
            ],
        )
        verification_spy = FakeAgent(
            verification_result, "assess_source_credibility", 1
        )
        namespace["verification_agent"] = verification_spy
        verified = namespace["verify_claim"](
            {
                "normalized_claim": "A test claim",
                "domain": "testing",
                "evidence": researched["evidence"],
            }
        )

        self.assertEqual(len(verification_spy.calls), 1)
        self.assertEqual(verified["proposed_verdict"], "Supported")
        self.assertEqual(verified["supporting_urls"], ["https://example.gov/evidence"])
        self.assertEqual(verified["credibility"][0]["credibility"]["score"], 8)
        self.assertIn(
            "used assess_source_credibility 1 time(s)",
            verified["messages"][0].content,
        )


if __name__ == "__main__":
    unittest.main()
