import ast
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch


PROJECT_ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = PROJECT_ROOT / "PersonalizedLearningQuestGenerator.ipynb"


class NotebookBootstrapTests(unittest.TestCase):
    def setUp(self):
        self.module_patch = patch.dict(sys.modules, self._stubbed_modules())
        self.module_patch.start()

    def tearDown(self):
        self.module_patch.stop()

    def test_get_secret_reads_openai_key_from_temporary_dotenv(self):
        get_secret = self._execute_cell_two_imports_and_get_secret()

        with tempfile.TemporaryDirectory() as temp_directory:
            temporary_path = Path(temp_directory)
            (temporary_path / ".env").write_text("OPENAI_API_KEY=test-key\n", encoding="utf-8")
            with patch.object(Path, "cwd", return_value=temporary_path), patch.dict(
                os.environ, {}, clear=True
            ):
                self.assertEqual(get_secret("OPENAI_API_KEY"), "test-key")

    def test_only_cell_two_contains_python_imports(self):
        notebook = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
        for cell in notebook["cells"][2:]:
            if cell["cell_type"] != "code":
                continue
            tree = ast.parse("".join(cell["source"]), filename=cell["id"])
            imports = [node for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom))]
            self.assertEqual(imports, [], cell["id"])

    def _execute_cell_two_imports_and_get_secret(self):
        notebook = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
        tree = ast.parse("".join(notebook["cells"][1]["source"]), filename="cell-two")
        bootstrap_nodes = [
            node
            for node in tree.body
            if isinstance(node, (ast.Import, ast.ImportFrom))
            or isinstance(node, ast.FunctionDef) and node.name == "get_secret"
        ]
        module = ast.fix_missing_locations(ast.Module(body=bootstrap_nodes, type_ignores=[]))
        namespace = {}
        exec(compile(module, "cell-two", "exec"), namespace)
        return namespace["get_secret"]

    @staticmethod
    def _stubbed_modules():
        modules = {}

        def add_module(name, **attributes):
            module = types.ModuleType(name)
            module.__dict__.update(attributes)
            if "." in name:
                parent_name, child_name = name.rsplit(".", 1)
                parent = modules.setdefault(parent_name, types.ModuleType(parent_name))
                setattr(parent, child_name, module)
            modules[name] = module
            return module

        def dummy_type(name):
            return type(name, (), {})

        def load_dotenv(dotenv_path):
            for line in Path(dotenv_path).read_text(encoding="utf-8").splitlines():
                key, value = line.split("=", 1)
                os.environ.setdefault(key, value)

        add_module("ddgs", DDGS=dummy_type("DDGS"))
        add_module("dotenv", load_dotenv=load_dotenv)
        add_module("IPython")
        add_module("IPython.display", HTML=dummy_type("HTML"), display=lambda value: None)
        add_module("google")
        add_module("google.colab")
        add_module("google.colab.userdata", get=lambda key: None)
        add_module("langchain")
        add_module("langchain.agents", AgentState=dummy_type("AgentState"), create_agent=lambda *args, **kwargs: None)
        add_module("langchain.agents.middleware", HumanInTheLoopMiddleware=dummy_type("HumanInTheLoopMiddleware"))
        add_module(
            "langchain.messages",
            AIMessage=dummy_type("AIMessage"),
            HumanMessage=dummy_type("HumanMessage"),
            SystemMessage=dummy_type("SystemMessage"),
            ToolMessage=dummy_type("ToolMessage"),
        )
        add_module("langchain.tools", ToolRuntime=dummy_type("ToolRuntime"), tool=lambda function: function)
        add_module("langchain_core")
        add_module("langchain_core.messages", BaseMessage=dummy_type("BaseMessage"))
        add_module("langchain_core.runnables", RunnablePassthrough=dummy_type("RunnablePassthrough"))
        add_module("langchain_openai", ChatOpenAI=dummy_type("ChatOpenAI"))
        add_module("langgraph")
        add_module("langgraph.checkpoint")
        add_module("langgraph.checkpoint.memory", InMemorySaver=dummy_type("InMemorySaver"))
        add_module("langgraph.graph", END=object(), START=object(), StateGraph=dummy_type("StateGraph"))
        add_module("langgraph.graph.message", add_messages=lambda messages: messages)
        add_module("langgraph.store")
        add_module("langgraph.store.memory", InMemoryStore=dummy_type("InMemoryStore"))
        add_module(
            "langgraph.types",
            Command=dummy_type("Command"),
            Interrupt=dummy_type("Interrupt"),
            interrupt=lambda value: value,
        )
        add_module(
            "pydantic",
            BaseModel=dummy_type("BaseModel"),
            Field=lambda *args, **kwargs: None,
            SecretStr=str,
            model_validator=lambda *args, **kwargs: lambda function: function,
        )
        return modules


if __name__ == "__main__":
    unittest.main()
