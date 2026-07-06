from gevent import monkey

# Must happen before any other module imports socket/ssl/threading (eel's server and our
# own outbound HTTP calls to Ollama both rely on this for real concurrency): without it,
# a blocking network call in one Eel-exposed function call starves every other concurrent
# call (like a "stop generating" button click) until it finishes.
monkey.patch_all()

from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parent
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from astra.main import start


if __name__ == "__main__":
    start()
