import unittest
from pathlib import Path
import sys
import math
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).parent))

from notebook_test_support import load_cells


def completed_state(**overrides):
    state = {
        "quest_id": "quest-original",
        "exported_at": "2026-08-30T00:00:00+00:00",
        "subject": "Python",
        "learning_goal": "Learn variables",
        "starting_level": "beginner",
        "curriculum": {
            "title": "Python Quest",
            "subject": "Python",
            "learning_goal": "Learn variables",
            "starting_level": "beginner",
            "lessons": [
                {"lesson_id": "lesson-1", "topic": "Variables", "objective": "Store values", "key_concepts": ["name", "value"], "prerequisite": ""},
                {"lesson_id": "lesson-2", "topic": "Types", "objective": "Use types", "key_concepts": ["string", "integer"], "prerequisite": "lesson-1"},
                {"lesson_id": "lesson-3", "topic": "Expressions", "objective": "Evaluate expressions", "key_concepts": ["operator", "result"], "prerequisite": "lesson-2"},
            ],
        },
        "current_lesson_index": 1,
        "completed_topics": ["Variables"],
        "score_history": [90.0],
        "weak_areas": [],
        "lessons_needing_review": [],
        "preferred_difficulty": "medium",
        "current_difficulty": "medium",
        "messages": ["never persist"],
        "current_quiz": {"correct_answer": "never persist"},
    }
    state.update(overrides)
    return state


class NotebookPersistenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ns = load_cells(
            "cba705c4a2d20f96",
            "learning-quest-contracts",
            "learning-quest-tools",
            "learning-quest-agents",
            "learning-quest-workflow",
        )

    def test_serialize_profile_round_trips_durable_fields_only(self):
        profile_json = self.ns["serialize_profile"](completed_state())
        profile = self.ns["LearningProfile"].model_validate_json(profile_json)

        self.assertEqual(profile.schema_version, 1)
        self.assertEqual(profile.completed_topics, ["Variables"])
        self.assertNotIn("OPENAI_API_KEY", profile_json)
        self.assertNotIn("messages", profile_json)
        self.assertNotIn("correct_answer", profile_json)

    def test_profile_rejects_unknown_schema_version(self):
        profile = self.ns["LearningProfile"].model_validate(completed_state())
        with self.assertRaises(ValueError):
            self.ns["LearningProfile"].model_validate({**profile.model_dump(), "schema_version": 2})

    def test_profile_rejects_invalid_position_scores_and_inconsistent_curriculum(self):
        inconsistent_curriculum = {
            **completed_state()["curriculum"],
            "subject": "JavaScript",
        }
        invalid_profiles = {
            "index past curriculum": completed_state(current_lesson_index=4),
            "completed topics do not match index": completed_state(completed_topics=["Types"]),
            "completed topic count differs from index": completed_state(completed_topics=[]),
            "negative score": completed_state(score_history=[-0.01]),
            "score above one hundred": completed_state(score_history=[100.01]),
            "infinite score": completed_state(score_history=[math.inf]),
            "nan score": completed_state(score_history=[math.nan]),
            "profile subject differs from curriculum": completed_state(curriculum=inconsistent_curriculum),
            "profile learning goal differs from curriculum": completed_state(learning_goal="A different goal"),
            "profile starting level differs from curriculum": completed_state(starting_level="advanced"),
        }
        for defect, profile in invalid_profiles.items():
            with self.subTest(defect=defect):
                with self.assertRaises(ValueError):
                    self.ns["LearningProfile"].model_validate(profile)

    def test_export_progress_rejects_unknown_thread(self):
        graph = MagicMock()
        graph.get_state.return_value = MagicMock(values={})
        with patch.dict(self.ns, {"learning_quest_graph": graph}):
            with self.assertRaises(KeyError):
                self.ns["export_progress"]("missing")

    def test_import_progress_restores_durable_state_and_reports_original_quest(self):
        profile_json = self.ns["LearningProfile"].model_validate(completed_state()).model_dump_json()
        graph = MagicMock()
        graph.invoke.return_value = {"__interrupt__": (MagicMock(value={"kind": "lesson_quiz"}),)}
        with patch.dict(self.ns, {"learning_quest_graph": graph}):
            result = self.ns["import_progress"](profile_json)

        self.assertEqual(result["status"], "awaiting_answers")
        self.assertEqual(result["restored_from_quest_id"], "quest-original")
        initial_state = graph.invoke.call_args.args[0]
        self.assertTrue(initial_state["restore_mode"])
        self.assertEqual(initial_state["completed_topics"], ["Variables"])
        self.assertEqual(initial_state["score_history"], [90.0])
        self.assertEqual(initial_state["progress_percentage"], 33.33)

    def test_completed_profile_import_retains_full_progress_and_completes(self):
        state = completed_state(
            current_lesson_index=3,
            completed_topics=["Variables", "Types", "Expressions"],
            score_history=[90.0, 85.0, 95.0],
        )
        profile_json = self.ns["LearningProfile"].model_validate(state).model_dump_json()
        graph = MagicMock()
        graph.invoke.return_value = {"session_status": "completed", "final_summary": {"completion_percentage": 100.0}}
        with patch.dict(self.ns, {"learning_quest_graph": graph}):
            result = self.ns["import_progress"](profile_json)

        initial_state = graph.invoke.call_args.args[0]
        self.assertEqual(initial_state["current_lesson_index"], 3)
        self.assertEqual(initial_state["completed_topics"], ["Variables", "Types", "Expressions"])
        self.assertEqual(initial_state["progress_percentage"], 100.0)
        self.assertEqual(result["status"], "completed")


if __name__ == "__main__":
    unittest.main()
