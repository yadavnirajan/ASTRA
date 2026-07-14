import eel

from ..commands.handlers import CommandHandler

handler = CommandHandler()


@eel.expose
def playAssistantSound():
    from ..services.sound_service import playAssistantSound as play_sound

    return play_sound()


@eel.expose
def processCommand(command):
    return handler.process_command(command)


@eel.expose
def clearConversation():
    return handler.clear_conversation()


@eel.expose
def getAssistantStatus():
    return handler.get_status()


@eel.expose
def setAiProvider(provider):
    return handler.ai_service.set_provider(provider)


@eel.expose
def setAiModel(model_name):
    return handler.ai_service.set_model(model_name)


@eel.expose
def getAvailableOllamaModels():
    return handler.ai_service.get_available_models()


@eel.expose
def getCurrentAiModel():
    return handler.ai_service.get_model()


@eel.expose
def processCommandStream(command):
    handler.process_command_stream(command)


@eel.expose
def stopGeneration():
    return handler.stop_generation()


@eel.expose
def notifyWakeWord(message):
    from ..services.system_control import notify, show_wake_overlay

    notify(message or "Listening...", title="Astra")
    show_wake_overlay()
