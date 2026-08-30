import ast
import json
import os
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "ViralFactChecker.ipynb"


class MissingUserData:
    @staticmethod
    def get(key):
        return None


class NotebookBootstrapTests(unittest.TestCase):
    def test_cell_two_reads_openai_key_from_local_env_when_colab_secret_is_missing(self):
        notebook = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
        cell_two_source = "".join(notebook["cells"][1]["source"])
        tree = ast.parse(cell_two_source, filename="notebook_cell_2")

        relevant_nodes = []
        for node in tree.body:
            if isinstance(node, ast.Import) and any(alias.name == "os" for alias in node.names):
                relevant_nodes.append(node)
            elif isinstance(node, ast.ImportFrom) and node.module in {"pathlib", "dotenv"}:
                relevant_nodes.append(node)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "get_secret":
                relevant_nodes.append(node)

        bootstrap = ast.Module(body=relevant_nodes, type_ignores=[])
        ast.fix_missing_locations(bootstrap)
        namespace = {"userdata": MissingUserData()}
        exec(compile(bootstrap, "notebook_cell_2", "exec"), namespace)

        previous_directory = Path.cwd()
        with tempfile.TemporaryDirectory() as temporary_directory:
            try:
                os.chdir(temporary_directory)
                Path(".env").write_text("OPENAI_API_KEY=test-from-env\n", encoding="utf-8")
                self.assertEqual(namespace["get_secret"]("OPENAI_API_KEY"), "test-from-env")
            finally:
                os.chdir(previous_directory)


if __name__ == "__main__":
    unittest.main()
