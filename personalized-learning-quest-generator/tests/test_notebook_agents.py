import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent))

from notebook_test_support import load_cells


class FakeAgent:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def invoke(self, request):
        self.calls.append(request)
        return self.response


def make_plan(namespace, lesson_count=5):
    return namespace["CurriculumPlan"](
        title="SQL Join Quest",
        subject="SQL",
        learning_goal="Use SQL joins",
        starting_level="beginner",
        lessons=[
            namespace["LessonDefinition"](
                lesson_id=f"lesson-{index}",
                topic=f"Join topic {index}",
                objective=f"Apply join concept {index}",
                key_concepts=[f"concept-{index}", f"example-{index}"],
            )
            for index in range(1, lesson_count + 1)
        ],
    )


class NotebookAgentsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ns = load_cells(
            "cba705c4a2d20f96",
            "learning-quest-contracts",
            "learning-quest-tools",
            "learning-quest-agents",
        )

    def test_agents_are_distinct_and_expose_their_required_tools(self):
        curriculum_agent = self.ns["curriculum_agent"]
        resource_agent = self.ns["resource_agent"]
        quiz_agent = self.ns["quiz_agent"]

        self.assertIsNot(curriculum_agent, resource_agent)
        self.assertIsNot(resource_agent, quiz_agent)
        resource_tools = set(resource_agent.nodes["tools"].bound.tools_by_name)
        quiz_tools = set(quiz_agent.nodes["tools"].bound.tools_by_name)
        self.assertEqual(resource_tools, {"search_wikipedia", "search_web"})
        self.assertEqual(quiz_tools, {"score_quiz"})

    def test_curriculum_creation_accepts_default_size_and_explicit_sizes(self):
        for request, lesson_count in [
            ("Learn SQL joins", 5),
            ("Learn SQL joins in 3 lessons", 3),
            ("Learn SQL joins in 10 modules", 10),
        ]:
            with self.subTest(request=request):
                fake_agent = FakeAgent({"structured_response": make_plan(self.ns, lesson_count)})
                with patch.dict(self.ns, {"curriculum_agent": fake_agent}):
                    update = self.ns["create_curriculum"]({
                        "original_request": request,
                        "subject": "SQL",
                        "learning_goal": "Use SQL joins",
                        "starting_level": "beginner",
                        "preferred_difficulty": "easy",
                        "plan_feedback": "",
                    })
                self.assertEqual(len(update["curriculum"]["lessons"]), lesson_count)

    def test_explicit_lesson_count_is_preserved_when_invalid_agent_plan_falls_back(self):
        fake_agent = FakeAgent({"structured_response": make_plan(self.ns, 5)})
        with patch.dict(self.ns, {"curriculum_agent": fake_agent}):
            update = self.ns["create_curriculum"]({
                "original_request": "Learn SQL joins in 3 lessons",
                "subject": "SQL",
                "learning_goal": "Use SQL joins",
                "starting_level": "beginner",
                "preferred_difficulty": "easy",
                "plan_feedback": "",
            })
        self.assertEqual(len(update["curriculum"]["lessons"]), 3)
        self.assertTrue(update["recoverable_errors"])

    def test_requested_lesson_count_only_accepts_three_through_ten(self):
        self.assertEqual(self.ns["extract_requested_lesson_count"]("Make 3 lessons"), 3)
        self.assertEqual(self.ns["extract_requested_lesson_count"]("Make 10 modules"), 10)
        self.assertIsNone(self.ns["extract_requested_lesson_count"]("Make 2 lessons"))
        self.assertIsNone(self.ns["extract_requested_lesson_count"]("Make 11 lessons"))
        self.assertIsNone(self.ns["extract_requested_lesson_count"]("Teach joins"))

    def test_review_plan_approval_routes_to_lesson_preparation(self):
        plan = make_plan(self.ns)
        with patch.dict(self.ns, {"interrupt": lambda payload: {"decision": "approve"}}):
            command = self.ns["review_plan"]({"curriculum": plan, "plan_revision_count": 0})
        self.assertEqual(command.goto, "prepare_lesson")
        self.assertTrue(command.update["plan_approved"])

    def test_review_plan_revision_records_feedback_and_recreates_curriculum(self):
        plan = make_plan(self.ns)
        with patch.dict(self.ns, {"interrupt": lambda payload: {"decision": "revise", "feedback": "Add joins"}}):
            command = self.ns["review_plan"]({"curriculum": plan, "plan_revision_count": 0})
        self.assertEqual(command.goto, "create_curriculum")
        self.assertEqual(command.update["plan_feedback"], "Add joins")
        self.assertEqual(command.update["plan_revision_count"], 1)

    def test_review_plan_rejects_blank_revision_feedback(self):
        plan = make_plan(self.ns)
        with patch.dict(self.ns, {"interrupt": lambda payload: {"decision": "revise", "feedback": "  "}}):
            command = self.ns["review_plan"]({"curriculum": plan, "plan_revision_count": 0})
        self.assertEqual(command.goto, "review_plan")
        self.assertTrue(command.update["recoverable_errors"])

    def test_review_plan_rejects_a_fourth_revision_request(self):
        plan = make_plan(self.ns)
        with patch.dict(self.ns, {"interrupt": lambda payload: {"decision": "revise", "feedback": "Add joins"}}):
            command = self.ns["review_plan"]({"curriculum": plan, "plan_revision_count": 3})
        self.assertEqual(command.goto, "review_plan")
        self.assertEqual(command.update["plan_revision_count"], 3)

    def test_review_plan_cancel_ends_the_session(self):
        plan = make_plan(self.ns)
        with patch.dict(self.ns, {"interrupt": lambda payload: {"decision": "cancel"}}):
            command = self.ns["review_plan"]({"curriculum": plan, "plan_revision_count": 0})
        self.assertEqual(command.goto, self.ns["END"])
        self.assertEqual(command.update["session_status"], "cancelled")


if __name__ == "__main__":
    unittest.main()
