import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent))

from notebook_test_support import load_registered_module


class CurriculumAgentFake:
    def __init__(self, plan):
        self.plan = plan

    def invoke(self, request):
        return {"structured_response": self.plan}


class ResourceAgentFake:
    def __init__(self, module):
        self.module = module

    def invoke(self, request):
        payload = json.loads(request["messages"][0].content)
        topic = payload["lesson"]["topic"]
        slug = topic.lower().replace(" ", "-")
        wiki_url = f"https://en.wikipedia.org/wiki/{slug}"
        web_url = f"https://example.test/{slug}"
        wiki_record = {
            "title": f"{topic} reference",
            "url": wiki_url,
            "snippet": f"Reference for {topic}",
            "source": "wikipedia",
            "query": topic,
        }
        web_record = {
            "title": f"{topic} practice",
            "url": web_url,
            "snippet": f"Practice for {topic}",
            "source": "web",
            "query": topic,
        }
        return {
            "messages": [
                self.module.ToolMessage(
                    content=json.dumps([wiki_record]),
                    name="search_wikipedia",
                    tool_call_id=f"wiki-{slug}",
                ),
                self.module.ToolMessage(
                    content=json.dumps([web_record]),
                    name="search_web",
                    tool_call_id=f"web-{slug}",
                ),
            ],
            "structured_response": {
                "lesson_topic": topic,
                "explanation": f"Explanation for {topic}.",
                "examples": [f"Example for {topic}."],
                "practice_tip": f"Practice {topic} in a small exercise.",
                "resource_urls": [wiki_url, web_url],
                "limitations": [],
            },
        }


class QuizAgentFake:
    def __init__(self, module):
        self.module = module

    def invoke(self, request):
        payload = json.loads(request["messages"][0].content)
        if payload["mode"] == "create":
            lesson = payload["lesson"]
            first, second = lesson["key_concepts"][:2]
            quiz = {
                "lesson_topic": lesson["topic"],
                "difficulty": payload["difficulty"],
                "questions": [
                    {
                        "question_id": "q1",
                        "kind": "multiple_choice",
                        "prompt": f"Which concept belongs to {lesson['topic']}?",
                        "options": {"A": first, "B": "unrelated"},
                        "correct_answer": "A",
                        "required_concepts": [],
                        "points": 1.0,
                        "explanation": f"{first} belongs to this lesson.",
                    },
                    {
                        "question_id": "q2",
                        "kind": "multiple_choice",
                        "prompt": f"Which second concept belongs to {lesson['topic']}?",
                        "options": {"A": "unrelated", "B": second},
                        "correct_answer": "B",
                        "required_concepts": [],
                        "points": 1.0,
                        "explanation": f"{second} belongs to this lesson.",
                    },
                    {
                        "question_id": "q3",
                        "kind": "short_answer",
                        "prompt": f"Connect {first} and {second}.",
                        "options": {},
                        "correct_answer": "",
                        "required_concepts": [first, second],
                        "points": 2.0,
                        "explanation": f"A complete answer mentions {first} and {second}.",
                    },
                ],
            }
            return {"structured_response": {"mode": "create", "quiz": quiz}}

        score = self.module.score_quiz.invoke({
            "quiz": payload["quiz"],
            "answers": payload["answers"],
        })
        return {
            "messages": [self.module.ToolMessage(
                content=json.dumps(score),
                name="score_quiz",
                tool_call_id="score-call",
            )],
            "structured_response": {
                "mode": "grade",
                "feedback": "Use the per-question feedback to guide the next step.",
                "weak_concepts": score["missed_concepts"],
                "suggested_difficulty": "medium",
            },
        }


class NoNetworkTool:
    def __init__(self):
        self.calls = []

    def invoke(self, request):
        self.calls.append(request)
        raise AssertionError("The fake agents supplied all required tool messages; no network fallback is allowed.")


class CompiledGraphOfflineIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.module = load_registered_module(
            "cba705c4a2d20f96",
            "learning-quest-contracts",
            "learning-quest-tools",
            "learning-quest-agents",
            "learning-quest-workflow",
        )

    @classmethod
    def tearDownClass(cls):
        sys.modules.pop(cls.module.__name__, None)

    def test_real_compiled_graph_covers_remediation_advance_restore_and_completion_offline(self):
        self.assertIs(sys.modules[self.module.__name__], self.module)
        self.assertIsNotNone(self.module.learning_quest_graph.checkpointer)
        plan = {
            "title": "Offline SQL Quest",
            "subject": "SQL",
            "learning_goal": "Use SQL joins safely",
            "starting_level": "intermediate",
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
                    "topic": "Join selection",
                    "objective": "Choose the correct join",
                    "key_concepts": ["result shape", "join choice"],
                    "prerequisite": "lesson-2",
                },
            ],
        }
        curriculum_agent = CurriculumAgentFake(plan)
        resource_agent = ResourceAgentFake(self.module)
        quiz_agent = QuizAgentFake(self.module)
        wikipedia = NoNetworkTool()
        web = NoNetworkTool()

        with patch.dict(self.module.__dict__, {
            "curriculum_agent": curriculum_agent,
            "resource_agent": resource_agent,
            "quiz_agent": quiz_agent,
            "search_wikipedia": wikipedia,
            "search_web": web,
        }):
            result = self.module.execute_workflow("Teach me SQL joins in 3 lessons")
            self.assertEqual(result["status"], "awaiting_plan_review")
            self.assertIn("agent_trace", result)
            self.assertTrue(result["agent_trace"])
            thread_id = result["thread_id"]

            result = self.module.resume_workflow(thread_id, {"decision": "approve"})
            self.assertEqual(result["status"], "awaiting_answers")
            self.assertEqual(result["interrupt"]["current_difficulty"], "medium")

            result = self.module.resume_workflow(thread_id, {"answers": {
                "q1": "B", "q2": "A", "q3": "",
            }})
            self.assertEqual(result["status"], "awaiting_answers")
            self.assertEqual(result["previous_attempt"]["percentage"], 0.0)
            self.assertIn("remediation", result["previous_attempt"]["rationale"].lower())

            result = self.module.resume_workflow(thread_id, {"answers": {
                "q1": "A", "q2": "B", "q3": "join condition matching rows",
            }})
            self.assertEqual(result["status"], "awaiting_answers")
            self.assertEqual(result["previous_attempt"]["percentage"], 100.0)
            state_before_export = self.module.learning_quest_graph.get_state({
                "configurable": {"thread_id": thread_id}
            }).values
            self.assertEqual(state_before_export["current_lesson_index"], 1)
            self.assertEqual(state_before_export["progress_percentage"], 33.33)

            profile_json = self.module.export_progress(thread_id)
            restored = self.module.import_progress(profile_json)
            self.assertEqual(restored["status"], "awaiting_answers")
            self.assertEqual(restored["restored_from_quest_id"], thread_id)
            self.assertEqual(restored["interrupt"]["progress"]["completion_percentage"], 33.33)
            self.assertTrue(restored["agent_trace"])
            restored_thread_id = restored["thread_id"]

            result = self.module.resume_workflow(restored_thread_id, {"answers": {
                "q1": "A", "q2": "B", "q3": "null padding unmatched rows",
            }})
            self.assertEqual(result["status"], "awaiting_answers")
            self.assertEqual(result["previous_attempt"]["percentage"], 100.0)

            result = self.module.resume_workflow(restored_thread_id, {"answers": {
                "q1": "A", "q2": "B", "q3": "result shape join choice",
            }})

        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["summary"]["completion_percentage"], 100.0)
        self.assertEqual(result["previous_attempt"]["percentage"], 100.0)
        self.assertTrue(result["agent_trace"])
        self.assertEqual(wikipedia.calls, [])
        self.assertEqual(web.calls, [])


if __name__ == "__main__":
    unittest.main()
