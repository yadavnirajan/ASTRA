import warnings

# Both are informational, not actual problems: several google.* packages each warn
# about Python 3.9 being EOL (worded differently per package), and urllib3 warns that
# this system's LibreSSL isn't OpenSSL. Neither affects functionality.
#
# The google warnings are filtered by originating module (catches every package's
# wording in one rule; FutureWarning is a builtin so there's no import-order concern).
# The urllib3 one is filtered by message text instead of importing its warning class,
# since `from urllib3.exceptions import NotOpenSSLWarning` would itself trigger the
# warning by initializing the urllib3 package before the filter is even registered.
warnings.filterwarnings("ignore", category=FutureWarning, module=r"google(\..*)?$")
warnings.filterwarnings("ignore", message=r"urllib3 v2 only supports OpenSSL.*")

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
