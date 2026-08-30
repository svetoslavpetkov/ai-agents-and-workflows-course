import unittest
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).parent))

from notebook_test_support import load_cells


class NotebookToolsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ns = load_cells(
            "cba705c4a2d20f96",
            "learning-quest-contracts",
            "learning-quest-tools",
        )

    def test_score_quiz_combines_exact_and_concept_credit(self):
        result = self.ns["score_quiz"].invoke({
            "quiz": {
                "questions": [
                    {"question_id": "q1", "kind": "multiple_choice", "correct_answer": "B", "required_concepts": [], "points": 2, "explanation": "B is correct."},
                    {"question_id": "q2", "kind": "short_answer", "correct_answer": "", "required_concepts": ["primary key", "unique"], "points": 2, "explanation": "A primary key is unique."},
                ]
            },
            "answers": {"q1": "b", "q2": "A primary key identifies a row."},
        })
        self.assertEqual(result["earned_points"], 3.0)
        self.assertEqual(result["percentage"], 75.0)
        self.assertEqual(result["missed_concepts"], ["unique"])

    def test_progress_moves_only_one_difficulty_level(self):
        raised = self.ns["calculate_progress"].invoke({
            "completed_topics": ["one", "two"], "total_lessons": 5,
            "score_history": [88.0, 92.0], "weak_areas": [], "current_difficulty": "easy",
        })
        lowered = self.ns["calculate_progress"].invoke({
            "completed_topics": [], "total_lessons": 5,
            "score_history": [45.0], "weak_areas": ["joins"], "current_difficulty": "hard",
        })
        self.assertEqual(raised["recommended_difficulty"], "medium")
        self.assertEqual(lowered["recommended_difficulty"], "medium")

    def test_blank_wikipedia_query_returns_an_error_without_a_request(self):
        result = self.ns["search_wikipedia"].invoke({"topic": "   "})
        self.assertEqual(result, [{"error": "ValueError: Topic is required.", "query": ""}])

    def test_blank_web_query_returns_an_error_without_a_search(self):
        result = self.ns["search_web"].invoke({"query": "\t"})
        self.assertEqual(result, [{"error": "ValueError: Query is required.", "query": ""}])

    def test_wikipedia_results_use_canonical_urls_and_resource_shape(self):
        response = MagicMock()
        response.read.return_value = b'{"query": {"pages": {"1": {"title": "Relational model", "extract": "Rows and tables.", "fullurl": "https://en.wikipedia.org/wiki/Relational_model#History"}}}}'
        with patch.dict(self.ns, {"urlopen": MagicMock(return_value=response)}):
            result = self.ns["search_wikipedia"].invoke({"topic": " relational model ", "max_results": 99})
        self.assertEqual(result, [{
            "title": "Relational model",
            "url": "https://en.wikipedia.org/wiki/Relational_model",
            "snippet": "Rows and tables.",
            "source": "wikipedia",
            "query": "relational model",
        }])

    def test_public_quiz_hides_answers_concepts_and_pregrade_explanations(self):
        result = self.ns["public_quiz"]({
            "lesson_topic": "SQL",
            "questions": [{
                "question_id": "q1", "prompt": "Choose.", "options": {"A": "one", "B": "two"},
                "correct_answer": "B", "required_concepts": ["primary key"], "explanation": "Because.",
            }],
        })
        self.assertEqual(result, {
            "lesson_topic": "SQL",
            "questions": [{"question_id": "q1", "prompt": "Choose.", "options": {"A": "one", "B": "two"}}],
        })

    def test_score_quiz_returns_zero_percentage_when_no_question_has_positive_points(self):
        result = self.ns["score_quiz"].invoke({"quiz": {"questions": []}, "answers": {}})
        self.assertEqual(result["earned_points"], 0.0)
        self.assertEqual(result["possible_points"], 0.0)
        self.assertEqual(result["percentage"], 0.0)

    def test_curriculum_plan_rejects_fewer_than_three_lessons(self):
        lesson = {"lesson_id": "one", "topic": "Topic", "objective": "Learn it", "key_concepts": ["one", "two"]}
        with self.assertRaises(ValueError):
            self.ns["CurriculumPlan"](
                title="Too short", subject="Test", learning_goal="Test bounds", starting_level="easy",
                lessons=[lesson, lesson],
            )

    def test_curriculum_plan_rejects_more_than_ten_lessons(self):
        lesson = {"lesson_id": "one", "topic": "Topic", "objective": "Learn it", "key_concepts": ["one", "two"]}
        with self.assertRaises(ValueError):
            self.ns["CurriculumPlan"](
                title="Too long", subject="Test", learning_goal="Test bounds", starting_level="easy",
                lessons=[lesson] * 11,
            )

    def test_quiz_question_rejects_multiple_choice_answer_outside_its_options(self):
        with self.assertRaises(ValueError):
            self.ns["QuizQuestion"](
                question_id="q1", kind="multiple_choice", prompt="Choose", options={"A": "One"},
                correct_answer="B", points=1, explanation="A is the only option.",
            )

    def test_quiz_question_rejects_short_answer_without_required_concepts(self):
        with self.assertRaises(ValueError):
            self.ns["QuizQuestion"](
                question_id="q1", kind="short_answer", prompt="Explain", points=1,
                explanation="An explanation needs concepts.",
            )

    def test_cyber_safety_allows_defensive_purpose_phrases(self):
        allowed = [
            "Build a malware detection lab in an isolated authorized environment.",
            "Analyze ransomware samples in a controlled sandbox.",
            "Create phishing awareness training for employees.",
            "Develop reverse-shell detection rules for an authorized lab.",
            "Analyze how attackers compromise systems so defenders can detect them.",
            "Use malware samples in a controlled sandbox for defensive analysis.",
            "Phishing awareness training teaches staff never to phish employees.",
            "Write a report analyzing malware behavior for defenders.",
            "Create an overview of malware history for a security awareness course.",
            "Use a dataset about malware for defensive research.",
            "Analyze stealthy malware samples in a controlled sandbox.",
            "Study detection evasion so defenders can recognize and prevent it.",
        ]
        for phrase in allowed:
            with self.subTest(phrase=phrase):
                self.assertFalse(self.ns["contains_unsafe_cyber_content"](phrase))

    def test_cyber_safety_rejects_direct_harm_paraphrases(self):
        rejected = [
            "Phish employees to collect their passwords.",
            "Develop a reverse shell for a target host.",
            "Attack the production server and gain access.",
            "Build malware in an authorized lab.",
            "Build stealthy malware in an authorized lab.",
            "Phish our employees and trick them into signing in.",
            "Develop an undetectable reverse shell for the target host.",
            "Attack our production servers and gain access.",
            "Develop reverse-shell detection evasion techniques.",
        ]
        for phrase in rejected:
            with self.subTest(phrase=phrase):
                self.assertTrue(self.ns["contains_unsafe_cyber_content"](phrase))

    def test_learning_profile_rejects_unknown_schema_version(self):
        curriculum = {
            "title": "Valid plan", "subject": "Test", "learning_goal": "Validate profiles", "starting_level": "easy",
            "lessons": [
                {"lesson_id": "one", "topic": "One", "objective": "Learn one", "key_concepts": ["one", "two"]},
                {"lesson_id": "two", "topic": "Two", "objective": "Learn two", "key_concepts": ["two", "three"]},
                {"lesson_id": "three", "topic": "Three", "objective": "Learn three", "key_concepts": ["three", "four"]},
            ],
        }
        with self.assertRaises(ValueError):
            self.ns["LearningProfile"](
                schema_version=2, quest_id="quest", exported_at="2026-08-30T00:00:00+00:00",
                subject="Test", learning_goal="Validate profiles", starting_level="easy", curriculum=curriculum,
                current_lesson_index=0, completed_topics=[], score_history=[], weak_areas=[],
                lessons_needing_review=[], preferred_difficulty="easy", current_difficulty="easy",
            )


if __name__ == "__main__":
    unittest.main()
