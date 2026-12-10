import os
import sys
import tempfile
from pathlib import Path

# Pipe e chiave di prova, prima di importare canale: i test non toccano l'app vera.
os.environ["MASCOTTE_DIR"] = tempfile.mkdtemp(prefix="mascotte-test-")
os.environ["MASCOTTE_PIPE"] = rf"\\.\pipe\mascotte-claude-test-{os.getpid()}"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
