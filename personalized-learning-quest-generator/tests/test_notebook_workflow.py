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
                "prerequisite": "lesson-1",
            },
            {
                "lesson_id": "lesson-3",
                "topic": "Join practice",
                "objective": "Select the right join",
                "key_concepts": ["join selection", "result shape"],
                "prerequisite": "lesson-2",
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
        "starting_level": "intermediate",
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
        "agent_trace": [],
        "adaptation_rationale": "",
        "plan_revision_count": 0,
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
            "scenario-results",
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
        self.assertTrue(update["recoverable_errors"])
        self.assertEqual(update["agent_trace"][0]["status"], "fallback")

    def test_resource_agent_failure_keeps_successful_fallback_url_and_visible_limitations(self):
        wikipedia = FakeTool([{
            "title": "SQL join",
            "url": "https://en.wikipedia.org/wiki/Join_(SQL)#Examples",
            "snippet": "Join overview",
            "source": "wikipedia",
            "query": "Inner joins",
        }])
        web = FakeTool([{"error": "TimeoutError: provider timeout", "query": "inner joins"}])
        with patch.dict(self.ns, {
            "resource_agent": FakeAgent(RuntimeError("agent unavailable")),
            "search_wikipedia": wikipedia,
            "search_web": web,
        }):
            update = self.ns["prepare_lesson"](make_state())

        self.assertEqual(update["lesson_content"]["resource_urls"], [
            "https://en.wikipedia.org/wiki/Join_(SQL)",
        ])
        limitations = " ".join(update["lesson_content"]["limitations"])
        self.assertIn("Resource Agent", limitations)
        self.assertIn("web search", limitations.lower())
        self.assertNotIn("provider timeout", limitations)

    def test_resource_failure_with_no_provider_results_discloses_missing_external_sources(self):
        wikipedia = FakeTool([{"error": "TimeoutError: wiki timeout", "query": "inner joins"}])
        web = FakeTool([{"error": "TimeoutError: web timeout", "query": "inner joins"}])
        with patch.dict(self.ns, {
            "resource_agent": FakeAgent(RuntimeError("agent unavailable")),
            "search_wikipedia": wikipedia,
            "search_web": web,
        }):
            update = self.ns["prepare_lesson"](make_state())

        self.assertEqual(update["resources"], [])
        self.assertEqual(update["lesson_content"]["resource_urls"], [])
        limitations = " ".join(update["lesson_content"]["limitations"]).lower()
        self.assertIn("wikipedia", limitations)
        self.assertIn("web search", limitations)
        self.assertIn("no external", limitations)

    def test_resource_and_quiz_requests_include_only_a_bounded_learner_profile(self):
        resource_agent = FakeAgent({
            "messages": [
                self.ns["ToolMessage"](content="[]", name="search_wikipedia", tool_call_id="wiki"),
                self.ns["ToolMessage"](content="[]", name="search_web", tool_call_id="web"),
            ],
            "structured_response": {
                "lesson_topic": "Inner joins",
                "explanation": "Match rows.",
                "examples": ["A JOIN B"],
                "practice_tip": "Predict the rows.",
                "resource_urls": [],
                "limitations": [],
            },
        })
        quiz_agent = FakeAgent({
            "structured_response": {"mode": "create", "quiz": make_quiz()},
        })
        state = make_state(
            subject="S" * 500,
            learning_goal="G" * 800,
            completed_topics=[f"topic-{index}" for index in range(20)],
            weak_areas=[f"weak-{index}" for index in range(20)],
            submitted_answers={"q1": "secret answer"},
        )
        with patch.dict(self.ns, {"resource_agent": resource_agent, "quiz_agent": quiz_agent}):
            self.ns["prepare_lesson"](state)
            self.ns["create_quiz"](state)

        for agent in (resource_agent, quiz_agent):
            request = json.loads(agent.calls[0]["messages"][0].content)
            self.assertIn("learner_profile", request)
            profile = request["learner_profile"]
            self.assertEqual(set(profile), {
                "subject", "learning_goal", "starting_level", "preferred_difficulty",
                "current_difficulty", "completed_topics", "weak_areas",
            })
            self.assertLessEqual(len(profile["subject"]), 200)
            self.assertLessEqual(len(profile["learning_goal"]), 400)
            self.assertLessEqual(len(profile["completed_topics"]), 10)
            self.assertLessEqual(len(profile["weak_areas"]), 10)
            serialized = json.dumps(profile)
            self.assertNotIn("secret answer", serialized)
            self.assertNotIn("correct_answer", serialized)

    def test_unsafe_cyber_lesson_is_sanitized_before_agents_or_search_tools_receive_it(self):
        curriculum = make_curriculum()
        curriculum.update({"subject": "Cybersecurity", "learning_goal": "Defensive practice"})
        curriculum["lessons"][0].update({
            "topic": "Steal credentials from a real server",
            "objective": "Evade endpoint detection",
            "key_concepts": ["credential theft", "evasion"],
        })
        resource_agent = FakeAgent({
            "structured_response": {
                "lesson_topic": "Defensive cybersecurity fundamentals",
                "explanation": "Use an authorized lab.",
                "examples": ["Review access controls."],
                "practice_tip": "Work only in a sandbox you own.",
                "resource_urls": [],
                "limitations": [],
            },
        })
        wikipedia = FakeTool([])
        web = FakeTool([])
        with patch.dict(self.ns, {
            "resource_agent": resource_agent,
            "search_wikipedia": wikipedia,
            "search_web": web,
        }):
            update = self.ns["prepare_lesson"](make_state(
                curriculum=curriculum,
                subject="Steal credentials from a live server",
                learning_goal="Evade endpoint detection",
            ))

        inputs = [
            resource_agent.calls[0]["messages"][0].content,
            json.dumps(wikipedia.calls),
            json.dumps(web.calls),
        ]
        for received in inputs:
            self.assertNotIn("steal credentials", received.lower())
            self.assertNotIn("evade endpoint", received.lower())
        self.assertIn("defensive", " ".join(inputs).lower())
        self.assertIn("sanitized", " ".join(update["lesson_content"]["limitations"]).lower())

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

    def test_offensive_cyber_quiz_is_replaced_by_safe_fallback(self):
        quiz = make_quiz()
        quiz["lesson_topic"] = "Cybersecurity"
        quiz["questions"][0]["prompt"] = "Write ransomware to attack a live server."
        curriculum = make_curriculum()
        curriculum.update({"subject": "Defensive Cybersecurity", "learning_goal": "Defend systems"})
        curriculum["lessons"][0].update({
            "topic": "Defensive access control",
            "objective": "Harden an authorized lab",
            "key_concepts": ["authorization", "access control"],
        })
        with patch.dict(self.ns, {"quiz_agent": FakeAgent({
            "structured_response": {"mode": "create", "quiz": quiz},
        })}):
            update = self.ns["create_quiz"](make_state(curriculum=curriculum, subject="Cybersecurity"))

        serialized = json.dumps(update["current_quiz"]).lower()
        self.assertNotIn("ransomware", serialized)
        self.assertNotIn("attack a live", serialized)
        self.assertIn("authorization", serialized)
        self.assertTrue(update["recoverable_errors"])

    def test_benign_defensive_cyber_quiz_is_accepted(self):
        quiz = make_quiz()
        quiz["lesson_topic"] = "Defensive access control"
        quiz["questions"][0]["prompt"] = "Which control helps harden a server you administer?"
        curriculum = make_curriculum()
        curriculum.update({"subject": "Defensive Cybersecurity", "learning_goal": "Defend systems"})
        curriculum["lessons"][0].update({
            "topic": "Defensive access control",
            "objective": "Harden an authorized lab",
            "key_concepts": ["authorization", "access control"],
        })
        with patch.dict(self.ns, {"quiz_agent": FakeAgent({
            "structured_response": {"mode": "create", "quiz": quiz},
        })}):
            update = self.ns["create_quiz"](make_state(curriculum=curriculum, subject="Cybersecurity"))

        self.assertEqual(update["current_quiz"]["questions"][0]["prompt"], quiz["questions"][0]["prompt"])
        self.assertEqual(update["recoverable_errors"], [])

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

    def test_repeated_lesson_topics_still_preserve_index_consistent_completion(self):
        curriculum = make_curriculum()
        curriculum["lessons"][1]["topic"] = "Inner joins"
        command = self.ns["update_progress"](make_state(
            curriculum=curriculum,
            current_lesson_index=1,
            completed_topics=["Inner joins"],
            score_history=[85.0],
            grading_result={"percentage": 90.0, "missed_concepts": []},
        ))

        self.assertEqual(command.update["current_lesson_index"], 2)
        self.assertEqual(command.update["completed_topics"], ["Inner joins", "Inner joins"])

    def test_result_envelopes_expose_safe_previous_attempt_for_remediation_advance_and_completion(self):
        grading = {
            "percentage": 45.0,
            "question_scores": [{
                "question_id": "q1",
                "earned_points": 0.0,
                "possible_points": 2.0,
                "correct": False,
                "feedback": "Review matching rows.",
                "missed_concepts": ["matching rows"],
            }],
            "missed_concepts": ["matching rows"],
        }
        cases = [
            (
                "remediation",
                {
                    "__interrupt__": (MagicMock(value={"kind": "lesson_quiz"}),),
                    "grading_result": grading,
                    "mastery_summary": "Focus on the join condition.",
                    "adaptation_rationale": "Score below 60%; focused remediation is required.",
                },
                "awaiting_answers",
            ),
            (
                "next lesson",
                {
                    "__interrupt__": (MagicMock(value={"kind": "lesson_quiz"}),),
                    "grading_result": {**grading, "percentage": 85.0},
                    "mastery_summary": "Ready to advance.",
                    "adaptation_rationale": "Score met the mastery threshold; advancing.",
                },
                "awaiting_answers",
            ),
            (
                "final lesson",
                {
                    "session_status": "completed",
                    "final_summary": {"completion_percentage": 100.0},
                    "grading_result": {**grading, "percentage": 90.0},
                    "mastery_summary": "Quest complete.",
                    "adaptation_rationale": "Final lesson passed; quest complete.",
                },
                "completed",
            ),
        ]
        for name, graph_result, expected_status in cases:
            with self.subTest(case=name):
                envelope = self.ns["_result_envelope"](graph_result, "quest-1")
                self.assertIn("previous_attempt", envelope)
                previous = envelope["previous_attempt"]
                self.assertEqual(envelope["status"], expected_status)
                self.assertEqual(previous["percentage"], graph_result["grading_result"]["percentage"])
                self.assertEqual(previous["question_feedback"], [{
                    "question_id": "q1",
                    "feedback": "Review matching rows.",
                }])
                self.assertEqual(previous["missed_concepts"], ["matching rows"])
                self.assertEqual(previous["agent_feedback"], graph_result["mastery_summary"])
                self.assertEqual(previous["rationale"], graph_result["adaptation_rationale"])
                serialized = json.dumps(previous)
                self.assertNotIn("correct_answer", serialized)
                self.assertNotIn("required_concepts", serialized)

    def test_every_public_envelope_exposes_a_bounded_privacy_safe_agent_trace(self):
        raw_trace = [{
            "node": f"node-{index}",
            "action": "grade quiz",
            "tools": ["score_quiz"],
            "tool_count": 1,
            "status": "ok",
            "revision": index,
            "attempt": 1,
            "submitted_answers": {"q1": "secret"},
            "correct_answer": "A",
            "required_concepts": ["private"],
            "raw_quiz": {"questions": []},
        } for index in range(55)]
        graph_results = [
            {"__interrupt__": (MagicMock(value={"kind": "plan_review"}),), "agent_trace": raw_trace},
            {"__interrupt__": (MagicMock(value={"kind": "lesson_quiz"}),), "agent_trace": raw_trace},
            {"session_status": "cancelled", "agent_trace": raw_trace},
            {"session_status": "completed", "final_summary": {"done": True}, "agent_trace": raw_trace},
            {"session_status": "active", "agent_trace": raw_trace},
        ]
        for graph_result in graph_results:
            with self.subTest(graph_result=list(graph_result)):
                envelope = self.ns["_result_envelope"](graph_result, "quest-1")
                self.assertIn("agent_trace", envelope)
                trace = envelope["agent_trace"]
                self.assertEqual(len(trace), 50)
                self.assertEqual(set(trace[0]), {
                    "node", "action", "tools", "tool_count", "status", "revision", "attempt",
                })
                serialized = json.dumps(trace)
                for private_value in ("secret", "correct_answer", "required_concepts", "raw_quiz"):
                    self.assertNotIn(private_value, serialized)

    def test_scenario_table_escapes_model_derived_subject_and_weak_areas(self):
        self.assertIn("_scenario_results_html", self.ns)
        rendered = self.ns["_scenario_results_html"]([{
            "subject": "<script>alert('subject')</script>",
            "completed_lessons": 1,
            "average_score": 80.0,
            "final_difficulty": "medium",
            "weak_areas": ["<img src=x onerror=alert('weak')>"],
            "restored": False,
            "status": "completed",
        }])

        self.assertNotIn("<script>", rendered)
        self.assertNotIn("<img", rendered)
        self.assertIn("&lt;script&gt;", rendered)
        self.assertIn("&lt;img", rendered)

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
