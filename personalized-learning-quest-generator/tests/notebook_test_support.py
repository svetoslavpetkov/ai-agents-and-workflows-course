import json
import os
import sys
import tempfile
import types
import uuid
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = PROJECT_ROOT / "PersonalizedLearningQuestGenerator.ipynb"


def _load_cells_into(namespace, cell_ids):
    """Execute named notebook cells into a prepared namespace."""
    notebook = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    cells_by_id = {cell["id"]: cell for cell in notebook["cells"]}
    if len(cells_by_id) < len(cell_ids) or any(cell_id not in cells_by_id for cell_id in cell_ids):
        found = set(cells_by_id)
        missing = [cell_id for cell_id in cell_ids if cell_id not in found]
        raise KeyError(f"Notebook cells not found: {missing}")
    selected = [cells_by_id[cell_id] for cell_id in cell_ids]

    google = types.ModuleType("google")
    colab = types.ModuleType("google.colab")
    userdata = types.ModuleType("google.colab.userdata")
    userdata.get = lambda key: None
    colab.userdata = userdata
    google.colab = colab
    with tempfile.TemporaryDirectory() as temporary_directory:
        previous_directory = Path.cwd()
        temporary_path = Path(temporary_directory)
        (temporary_path / ".env").write_text("OPENAI_API_KEY=test-key\n", encoding="utf-8")
        try:
            os.chdir(temporary_path)
            module_overrides = {
                "google": google,
                "google.colab": colab,
                "google.colab.userdata": userdata,
            }
            missing = object()
            previous_modules = {
                name: sys.modules.get(name, missing)
                for name in module_overrides
            }
            sys.modules.update(module_overrides)
            try:
                for cell in selected:
                    if cell["cell_type"] == "code":
                        exec("".join(cell["source"]), namespace)
            finally:
                for name, previous in previous_modules.items():
                    if previous is missing:
                        sys.modules.pop(name, None)
                    else:
                        sys.modules[name] = previous
        finally:
            os.chdir(previous_directory)

    return namespace


def load_cells(*cell_ids):
    """Execute named notebook cells with a local test key and Colab stub."""
    return _load_cells_into({"__name__": "notebook_under_test"}, cell_ids)


def load_registered_module(*cell_ids):
    """Execute notebook cells in a real module kept registered for graph integration tests."""
    module_name = f"notebook_under_test_{uuid.uuid4().hex}"
    module = types.ModuleType(module_name)
    sys.modules[module_name] = module
    try:
        _load_cells_into(module.__dict__, cell_ids)
    except Exception:
        sys.modules.pop(module_name, None)
        raise
    return module
