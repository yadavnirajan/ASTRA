import eel

from .bridge import eel_bridge  # noqa: F401
from .config.settings import BASE_DIR
from .services.reminder_service import start_scheduler
from .services.sound_service import playAssistantSound


def start():
    eel.init(str(BASE_DIR / "frontend"))
    playAssistantSound()
    start_scheduler()
    eel.start("index.html", mode="chrome", host="localhost", block=True)


if __name__ == "__main__":
    start()
