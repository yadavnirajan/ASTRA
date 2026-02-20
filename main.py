import eel

eel.init("www")

# Eel will automatically try to find Chrome and open it in '--app' mode
eel.start('index.html', mode='chrome', host='localhost', block=True)
