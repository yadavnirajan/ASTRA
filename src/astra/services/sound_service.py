from playsound import playsound

from ..config.settings import START_SOUND


def playAssistantSound():
    if not START_SOUND.exists():
        return {"ok": False, "message": "Startup sound file is missing."}

    try:
        playsound(str(START_SOUND), block=False)
    except TypeError:
        playsound(str(START_SOUND))
    except Exception as error:
        return {"ok": False, "message": str(error)}

    return {"ok": True}
