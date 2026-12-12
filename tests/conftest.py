import os
import sys
import tempfile
from pathlib import Path

# Pipe e chiave di prova, prima di importare canale: i test non toccano l'app vera.
os.environ["MASCOTTE_DIR"] = tempfile.mkdtemp(prefix="mascotte-test-")
if sys.platform == "win32":
    os.environ["MASCOTTE_PIPE"] = rf"\\.\pipe\sharclaude-test-{os.getpid()}"
else:  # socket Unix nella cartella di prova
    os.environ["MASCOTTE_PIPE"] = os.path.join(os.environ["MASCOTTE_DIR"], "canale.sock")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
