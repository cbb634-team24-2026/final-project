"""Execute every cell using the invoking interpreter and reject warnings/errors."""
import json
import os
from pathlib import Path
import sys
import tempfile

os.environ.setdefault("IPYTHONDIR", str(Path(tempfile.gettempdir()) / "nhanes-clustering-ipython"))
os.environ.setdefault("JUPYTER_RUNTIME_DIR", str(Path(tempfile.gettempdir()) / "nhanes-clustering-jupyter"))
os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "nhanes-clustering-mpl"))

import nbformat
from nbclient import NotebookClient
from jupyter_client import KernelManager

HERE = Path(__file__).resolve().parent
os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "nhanes-clustering-mpl"))
notebook = nbformat.read(HERE / "cluster_analysis.ipynb", as_version=4)
socket_dir = tempfile.TemporaryDirectory(prefix="nhanes-clustering-kernel-")
km = KernelManager(kernel_name="python3", transport="ipc", ip=str(Path(socket_dir.name) / "kernel"))
km.kernel_spec.argv = [sys.executable, "-Xfrozen_modules=off", "-m", "ipykernel_launcher", "-f", "{connection_file}"]
client = NotebookClient(notebook, km=km, timeout=600, resources={"metadata": {"path": str(HERE)}})
try:
    client.execute()
finally:
    if km.has_kernel:
        km.shutdown_kernel(now=True)
    socket_dir.cleanup()
code_cells = [cell for cell in notebook.cells if cell.cell_type == "code"]
for cell in code_cells:
    assert cell.execution_count is not None
    for output in cell.get("outputs", []):
        assert output.output_type != "error", output
        if output.output_type == "stream" and output.name == "stderr":
            assert not output.text.strip(), output.text
nbformat.write(notebook, HERE / "cluster_analysis.ipynb")
report = dict(executed_code_cells=len(code_cells), errors=0, stderr_outputs=0, warnings_policy="error")
(HERE / "outputs" / "execution_validation.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report))
