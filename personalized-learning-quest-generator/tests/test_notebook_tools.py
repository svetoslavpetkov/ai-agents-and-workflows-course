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


if __name__ == "__main__":
    unittest.main()
