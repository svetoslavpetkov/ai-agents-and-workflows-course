import json
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).parent))

from notebook_test_support import load_cells


class FakeAgent:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def invoke(self, request):
        self.calls.append(request)
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


class FakeTool:
    def __init__(self, result):
        self.result = result
        self.calls = []

    def invoke(self, request):
        self.calls.append(request)
        return self.result


def make_curriculum():
    return {
        "title": "SQL Join Quest",
        "subject": "SQL",
        "learning_goal": "Use SQL joins",
        "starting_level": "beginner",
        "lessons": [
            {
                "lesson_id": "lesson-1",
                "topic": "Inner joins",
                "objective": "Combine matching rows",
                "key_concepts": ["join condition", "matching rows"],
                "prerequisite": "",
            },
            {
                "lesson_id": "lesson-2",
                "topic": "Outer joins",
                "objective": "Retain unmatched rows",
                "key_concepts": ["null padding", "unmatched rows"],
                "prerequisite": "Inner joins",
            },
            {
                "lesson_id": "lesson-3",
                "topic": "Join practice",
                "objective": "Select the right join",
                "key_concepts": ["join selection", "result shape"],
                "prerequisite": "Outer joins",
            },
        ],
    }


def make_quiz():
    return {
        "lesson_topic": "Inner joins",
        "difficulty": "medium",
        "questions": [
            {
                "question_id": "q1",
                "kind": "multiple_choice",
                "prompt": "Which keyword combines matching rows?",
                "options": {"A": "JOIN", "B": "GROUP BY"},
                "correct_answer": "A",
                "required_concepts": [],
                "points": 2.0,
                "explanation": "JOIN combines rows.",
            },
            {
                "question_id": "q2",
                "kind": "multiple_choice",
                "prompt": "Where is a join condition commonly written?",
                "options": {"A": "ON", "B": "LIMIT"},
                "correct_answer": "A",
                "required_concepts": [],
                "points": 2.0,
                "explanation": "ON supplies the condition.",
            },
            {
                "question_id": "q3",
                "kind": "short_answer",
                "prompt": "Explain an inner join.",
                "options": {},
                "correct_answer": "",
                "required_concepts": ["matching rows"],
                "points": 1.0,
                "explanation": "It retains matching rows.",
            },
        ],
    }


def make_state(**overrides):
    state = {
        "subject": "SQL",
        "learning_goal": "Use SQL joins",
        "curriculum": make_curriculum(),
        "current_lesson_index": 0,
        "lesson_content": {
            "lesson_topic": "Inner joins",
            "explanation": "An inner join retains matching rows.",
            "examples": ["SELECT * FROM a JOIN b ON a.id = b.id"],
            "practice_tip": "Predict the result first.",
            "resource_urls": ["https://example.test/joins"],
            "limitations": [],
        },
        "resources": [
            {
                "title": "Joins",
                "url": "https://example.test/joins",
                "snippet": "Join overview",
                "source": "web",
                "query": "inner joins",
            }
        ],
        "current_quiz": make_quiz(),
        "submitted_answers": {"q1": "A", "q2": "A", "q3": "matching rows"},
        "grading_result": {},
        "attempt_count": 1,
        "completed_topics": [],
        "score_history": [],
        "weak_areas": [],
        "lessons_needing_review": [],
        "preferred_difficulty": "medium",
        "current_difficulty": "medium",
        "progress_percentage": 0.0,
        "mastery_summary": "",
        "remediation_mode": False,
        "recoverable_errors": [],
    }
    state.update(overrides)
    return state


class NotebookWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ns = load_cells(
            "cba705c4a2d20f96",
            "learning-quest-contracts",
            "learning-quest-tools",
            "learning-quest-agents",
            "learning-quest-workflow",
            "scenario-helpers",
        )

    def test_prepare_lesson_uses_both_resource_tools_and_allow_lists_citations(self):
        wiki_records = [
            {
                "title": "Join",
                "url": "https://en.wikipedia.org/wiki/Join_(SQL)#Examples",
                "snippet": "SQL join overview",
                "source": "wikipedia",
                "query": "Inner joins",
            },
            {
                "title": "Duplicate",
                "url": "https://en.wikipedia.org/wiki/Join_(SQL)?oldid=1",
                "snippet": "Duplicate URL",
                "source": "wikipedia",
                "query": "Inner joins",
            },
        ]
        web_records = [
            {
                "title": "Join guide",
                "url": "https://example.test/sql-joins?campaign=test",
                "snippet": "A practical guide",
                "source": "web",
                "query": "Inner joins",
            }
        ]
        tool_message = self.ns["ToolMessage"](
            content=json.dumps(wiki_records),
            name="search_wikipedia",
            tool_call_id="wiki-call",
        )
        agent = FakeAgent({
            "messages": [tool_message],
            "structured_response": {
                "lesson_topic": "Inner joins",
                "explanation": "Match rows with an ON condition.",
                "examples": ["authors JOIN books"],
                "practice_tip": "Trace matching keys.",
                "resource_urls": [
                    "https://en.wikipedia.org/wiki/Join_(SQL)?another=1",
                    "https://example.test/sql-joins#examples",
                    "https://hallucinated.test/answer-key",
                ],
                "limitations": [],
            },
        })
        wikipedia = FakeTool([])
        web = FakeTool(web_records)

        with patch.dict(self.ns, {
            "resource_agent": agent,
            "search_wikipedia": wikipedia,
            "search_web": web,
        }):
            update = self.ns["prepare_lesson"](make_state(
                weak_areas=["join condition"], remediation_mode=True
            ))

        self.assertEqual(len(agent.calls), 1)
        request_text = agent.calls[0]["messages"][0].content
        self.assertIn('"difficulty": "medium"', request_text)
        self.assertIn('"weak_concepts": ["join condition"]', request_text)
        self.assertIn('"remediation_mode": true', request_text)
        self.assertEqual(wikipedia.calls, [])
        self.assertEqual(len(web.calls), 1)
        self.assertEqual(update["lesson_content"]["resource_urls"], [
            "https://en.wikipedia.org/wiki/Join_(SQL)",
            "https://example.test/sql-joins",
        ])
        self.assertEqual(
            [record["url"] for record in update["resources"]],
            [
                "https://en.wikipedia.org/wiki/Join_(SQL)",
                "https://example.test/sql-joins",
            ],
        )
        self.assertNotIn("hallucinated.test", json.dumps(update))

    def test_create_quiz_falls_back_to_valid_three_question_shape(self):
        agent = FakeAgent({
            "structured_response": {
                "mode": "create",
                "quiz": {
                    "lesson_topic": "Inner joins",
                    "difficulty": "medium",
                    "questions": [],
                },
            }
        })
        with patch.dict(self.ns, {"quiz_agent": agent}):
            update = self.ns["create_quiz"](make_state())

        quiz = update["current_quiz"]
        self.assertGreaterEqual(len(quiz["questions"]), 3)
        self.assertLessEqual(len(quiz["questions"]), 5)
        self.assertEqual(
            len([q for q in quiz["questions"] if q["kind"] == "multiple_choice"]),
            2,
        )
        self.assertEqual(
            len([q for q in quiz["questions"] if q["kind"] == "short_answer"]),
            1,
        )
        self.assertEqual(len({q["question_id"] for q in quiz["questions"]}), 3)
        self.assertTrue(all(q["points"] > 0 for q in quiz["questions"]))
        self.assertIn("join condition", json.dumps(quiz).lower())
        self.assertTrue(update["recoverable_errors"])

    def test_await_answers_hides_keys_and_reprompts_for_missing_question_ids(self):
        interrupt_mock = MagicMock(side_effect=[
            {"answers": {"q1": "A", "q2": "A"}},
            {"answers": {"q1": "A", "q2": "A", "q3": "matching rows"}},
        ])
        with patch.dict(self.ns, {"interrupt": interrupt_mock}):
            update = self.ns["await_answers"](make_state())

        self.assertEqual(interrupt_mock.call_count, 2)
        first_payload = interrupt_mock.call_args_list[0].args[0]
        second_payload = interrupt_mock.call_args_list[1].args[0]
        serialized = json.dumps(first_payload)
        self.assertEqual(first_payload["kind"], "lesson_quiz")
        self.assertNotIn("correct_answer", serialized)
        self.assertNotIn("required_concepts", serialized)
        self.assertNotIn("JOIN combines rows", serialized)
        self.assertIn("q3", second_payload["validation_message"])
        self.assertEqual(update["submitted_answers"]["q3"], "matching rows")

    def test_grade_answers_uses_deterministic_score_when_agent_tool_result_disagrees(self):
        incorrect_score = {
            "earned_points": 0.0,
            "possible_points": 5.0,
            "percentage": 0.0,
            "question_scores": [],
            "missed_concepts": ["invented"],
        }
        tool_message = self.ns["ToolMessage"](
            content=json.dumps(incorrect_score),
            name="score_quiz",
            tool_call_id="score-call",
        )
        agent = FakeAgent({
            "messages": [tool_message],
            "structured_response": {
                "mode": "grade",
                "quiz": None,
                "feedback": "Strong explanation.",
                "weak_concepts": [],
                "suggested_difficulty": "hard",
            },
        })
        with patch.dict(self.ns, {"quiz_agent": agent}):
            update = self.ns["grade_answers"](make_state())

        self.assertEqual(update["grading_result"]["percentage"], 100.0)
        self.assertNotIn("feedback", update["grading_result"])
        self.assertEqual(update["mastery_summary"], "Strong explanation.")
        self.assertTrue(update["recoverable_errors"])

    def test_eighty_five_percent_completes_topic_and_advances(self):
        command = self.ns["update_progress"](make_state(
            grading_result={"percentage": 85.0, "missed_concepts": []}
        ))
        self.assertEqual(command.goto, "prepare_lesson")
        self.assertEqual(command.update["current_lesson_index"], 1)
        self.assertEqual(command.update["completed_topics"], ["Inner joins"])
        self.assertEqual(command.update["attempt_count"], 1)

    def test_seventy_percent_advances_without_changing_difficulty(self):
        command = self.ns["update_progress"](make_state(
            grading_result={"percentage": 70.0, "missed_concepts": ["join condition"]}
        ))
        self.assertEqual(command.goto, "prepare_lesson")
        self.assertEqual(command.update["current_lesson_index"], 1)
        self.assertEqual(command.update["current_difficulty"], "medium")

    def test_first_score_below_sixty_routes_to_remediation(self):
        command = self.ns["update_progress"](make_state(
            grading_result={"percentage": 45.0, "missed_concepts": ["joins"]},
            attempt_count=1,
        ))
        self.assertEqual(command.goto, "prepare_lesson")
        self.assertTrue(command.update["remediation_mode"])
        self.assertEqual(command.update["attempt_count"], 2)
        self.assertEqual(command.update["current_lesson_index"], 0)
        self.assertIn("joins", command.update["weak_areas"])

    def test_second_score_below_sixty_advances_and_records_review_topic(self):
        command = self.ns["update_progress"](make_state(
            grading_result={"percentage": 55.0, "missed_concepts": ["join condition"]},
            attempt_count=2,
        ))
        self.assertEqual(command.goto, "prepare_lesson")
        self.assertEqual(command.update["current_lesson_index"], 1)
        self.assertEqual(command.update["attempt_count"], 1)
        self.assertFalse(command.update["remediation_mode"])
        self.assertIn("Inner joins", command.update["weak_areas"])
        self.assertIn("Inner joins", command.update["lessons_needing_review"])

    def test_last_lesson_routes_to_complete_quest(self):
        command = self.ns["update_progress"](make_state(
            current_lesson_index=2,
            completed_topics=["Inner joins", "Outer joins"],
            score_history=[85.0, 70.0],
            grading_result={"percentage": 90.0, "missed_concepts": []},
        ))
        self.assertEqual(command.goto, "complete_quest")
        self.assertEqual(command.update["current_lesson_index"], 3)

    def test_complete_quest_returns_required_summary(self):
        update = self.ns["complete_quest"](make_state(
            current_lesson_index=3,
            completed_topics=["Inner joins", "Outer joins", "Join practice"],
            score_history=[85.0, 70.0, 90.0],
            weak_areas=["join condition"],
            lessons_needing_review=["Inner joins"],
            current_difficulty="hard",
            progress_percentage=100.0,
        ))
        self.assertEqual(update["session_status"], "completed")
        self.assertEqual(update["final_summary"], {
            "subject": "SQL",
            "goal": "Use SQL joins",
            "completed_topics": ["Inner joins", "Outer joins", "Join practice"],
            "scores": [85.0, 70.0, 90.0],
            "average": 81.67,
            "weak_areas": ["join condition"],
            "review_topics": ["Inner joins"],
            "final_difficulty": "hard",
            "completion_percentage": 100.0,
        })

    def test_compiled_graph_has_all_lifecycle_nodes_and_a_checkpointer(self):
        graph = self.ns["learning_quest_graph"]
        graph_nodes = set(graph.get_graph().nodes)
        self.assertTrue({
            "create_curriculum", "review_plan", "prepare_lesson", "create_quiz",
            "await_answers", "grade_answers", "update_progress", "complete_quest",
        }.issubset(graph_nodes))
        self.assertIsNotNone(graph.checkpointer)

    def test_execute_workflow_returns_plan_review_envelope(self):
        graph = MagicMock()
        graph.invoke.return_value = {
            "__interrupt__": (MagicMock(value={"kind": "plan_review"}),),
        }
        with patch.dict(self.ns, {"learning_quest_graph": graph}):
            result = self.ns["execute_workflow"]("Learn SQL")

        self.assertEqual(result["status"], "awaiting_plan_review")
        self.assertTrue(result["thread_id"].startswith("quest-"))
        self.assertEqual(result["interrupt"]["kind"], "plan_review")
        graph.invoke.assert_called_once()

    def test_resume_workflow_validates_and_returns_answer_envelope(self):
        graph = MagicMock()
        graph.get_state.return_value = MagicMock(values={"quest_id": "quest-1"})
        graph.invoke.return_value = {
            "__interrupt__": (MagicMock(value={"kind": "lesson_quiz"}),),
        }
        with patch.dict(self.ns, {"learning_quest_graph": graph}):
            result = self.ns["resume_workflow"](" quest-1 ", {"answers": {}})

        self.assertEqual(result["status"], "awaiting_answers")
        self.assertEqual(result["thread_id"], "quest-1")
        self.assertEqual(graph.invoke.call_args.args[0].resume, {"answers": {}})
        with self.assertRaises(ValueError):
            self.ns["resume_workflow"](" ", {})
        with self.assertRaises(TypeError):
            self.ns["resume_workflow"]("quest-1", [])

    def test_build_demo_answers_rejects_partial_quiz_without_multiple_choice(self):
        graph = MagicMock()
        graph.get_state.return_value = MagicMock(values={
            "current_quiz": {
                "questions": [{
                    "question_id": "q1",
                    "kind": "short_answer",
                    "required_concepts": ["joins"],
                }]
            }
        })
        with patch.dict(self.ns, {"learning_quest_graph": graph}):
            with self.assertRaisesRegex(ValueError, "multiple-choice"):
                self.ns["build_demo_answers"]("quest-1", "partial")


if __name__ == "__main__":
    unittest.main()
