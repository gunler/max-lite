"""Where things are. Everything can be overridden with an environment variable."""

import os
from pathlib import Path

DATA = Path(os.environ.get("MAX_LITE_DATA") or Path.home() / ".local/share/max-lite/data")
WEB = Path(__file__).parent / "web"

HOST = os.environ.get("MAX_LITE_HOST", "0.0.0.0")
PORT = int(os.environ.get("MAX_LITE_PORT", "8080"))

#: The USB stick has its own, so it can take turns with an installation on the same address.
COOKIE = os.environ.get("MAX_LITE_COOKIE", "max_lite")
#: DELETE on the stick: then the database is one file, whenever it is pulled out.
JOURNAL = "DELETE" if os.environ.get("MAX_LITE_JOURNAL") == "DELETE" else "WAL"

LLM_URL = os.environ.get("MAX_LITE_LLM_URL", "http://127.0.0.1:8100").rstrip("/")
SEARCH_URL = os.environ.get("MAX_LITE_SEARCH_URL", "http://127.0.0.1:8101").rstrip("/")
#: With another name here, the documents get new vectors at the next start.
SEARCH_MODEL = os.environ.get("MAX_LITE_SEARCH_MODEL", "bge-m3")
LLM_MODEL = os.environ.get("MAX_LITE_LLM_MODEL", "chatt")
#: On a phone every app reaches 127.0.0.1, so there the model wants a key.
LLM_KEY = os.environ.get("MAX_LITE_LLM_KEY", "")
#: Off on Android when the user chose the chat only, without the search and vision models.
FILES = os.environ.get("MAX_LITE_FILES", "1") != "0"
#: What the model runs on, in Swedish. Only the Android app fills it in, since it tests that itself.
ENGINE = ""

#: The model is started with 36 864 tokens. Swedish text runs at about three
#: characters per token, so this leaves room for the answer and for thinking.
HISTORY_CHARS = 60_000
#: When the history is full it is cut to this, not by one message per turn.
#: The start then stays the same for many turns and the model can reuse it.
HISTORY_CHARS_AFTER_CUT = 30_000
MAX_QUESTION_CHARS = 30_000

#: The whole memory is in every prompt: at most about 2 000 tokens.
MEMORY_CHARS = 6_000
MEMORY_ITEM_CHARS = 300

MAX_DOCUMENT_BYTES = 50_000_000
MAX_PAGES = 1_000
#: Each takes several seconds on the Jetson.
MAX_SCANNED_PAGES = 100
PASSAGE_CHARS = 900
PASSAGES_PER_ANSWER = 5
#: A chosen document shorter than this is read whole: about 4 000 tokens.
WHOLE_DOCUMENT_CHARS = 12_000
#: How much nearer the question a passage must be than it is to everyday questions, or the
#: model never sees it: Bolt E2B lets passages that do not belong spoil the answer. Measured
#: with BGE-M3 on 47 questions. Another search model needs another number.
MIN_LIKENESS = float(os.environ.get("MAX_LITE_MIN_LIKENESS", "0.13"))

#: The socket that systemd answers on. See sandbox.py.
SANDBOX = os.environ.get("MAX_LITE_SANDBOX", "/run/max-lite-kod.sock")
RUN_SECONDS = 20
RUN_OUTPUT_CHARS = 50_000
#: What the model gets to see of what the code printed.
RUN_SHOWN_CHARS = 1_500

#: How much of a long document the model reads at a time in a job.
JOB_PART_CHARS = 12_000

MAX_PICTURE_BYTES = 25_000_000
MAX_PIXELS = 80_000_000
MAX_PICTURE_SIDE = 1_600
MAX_PICTURES = 4

ANSWER_TOKENS = 2_048
THINKING_TOKENS = 4_096
