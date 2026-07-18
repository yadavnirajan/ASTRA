$(document).ready(function () {
    var chatHistory = $("#ChatHistory");
    var chatbox = $("#chatbox");
    var sendButton = $("#SendBtn");
    var stopButton = $("#StopBtn");
    var micButton = $("#MicBtn");
    var cancelListenButton = $("#CancelListenBtn");
    var chatButton = $("#ChatBtn");
    var newChatButton = $("#NewChatBtn");
    var chatSidebar = $("#ChatSidebar");
    var siriMessage = $(".siri-message");
    var wave = null;
    var recognition = null;
    var suggestionsPanel = $("#suggestions-panel");
    var pendingVoiceReply = false;
    var wakeWordEnabled = true;
    var recognitionMode = "idle"; // "idle" | "wake_listening" | "command_listening"
    var switchingMode = false; // true while deliberately stopping recognition to change mode,
                                // so the resulting onend is ignored instead of treated as a real stop
    var ttsSpeaking = false;
    var wakeWordPattern = /^(?:hello\s+astra|hey\s+astra|astra)\b[,]?\s*/i;
    // Response actions that mean "Astra just asked a follow-up question and is waiting on
    // a spoken answer" - for these, go straight into command capture once she's done
    // talking instead of ambient wake-word listening, so the user doesn't have to say
    // "Astra" again just to answer her.
    var FOLLOWUP_LISTEN_ACTIONS = new Set(["ask_song_name", "confirm_pending"]);
    var commandCaptureWatchdog = null;
    var pendingCommandCapture = false; // true while switchingMode specifically means "wake session is
                                        // stopping so we can start command capture" (vs. e.g. a periodic refresh)

    if (window.speechSynthesis) {
        window.speechSynthesis.getVoices(); // kick off async voice list loading early
    }

    function startTextAnimation(selector, options) {
        if ($.fn.textillate) {
            $(selector).textillate(options);
        }
    }

    function addMessage(author, message, type) {
        chatHistory.find(".empty-state").remove();
        chatHistory.append(
            $("<div>").addClass("chat-message").addClass(type || "").append(
                $("<strong>").text(author + ": "),
                $("<span>").text(message)
            )
        );
        chatHistory.scrollTop(chatHistory[0].scrollHeight);
    }

    function resizeWave() {
        if (!wave || !wave.setWidth) {
            return;
        }

        var width = Math.min(window.innerWidth - 32, 800);
        wave.setWidth(width);
    }

    function showHome() {
        $("#SiriWave").attr("hidden", true);
        $("#oval").attr("hidden", false);
        cancelListenButton.prop("hidden", true);
    }

    function showListening(message) {
        siriMessage.text(message || "Listening");
        $("#oval").attr("hidden", true);
        $("#SiriWave").attr("hidden", false);
        cancelListenButton.prop("hidden", false);
    }

    function cancelCommandCapture() {
        if (commandCaptureWatchdog) {
            clearTimeout(commandCaptureWatchdog);
            commandCaptureWatchdog = null;
        }
        switchingMode = false;
        pendingCommandCapture = false;
        recognitionMode = "idle";
        if (recognition) {
            try { recognition.abort(); } catch (e) {}
        }
        showHome();
        startWakeListening();
    }

    function clearSuggestions() {
        suggestionsPanel.empty().attr("hidden", true).removeData("items");
    }

    function openSuggestion(item) {
        var command = item.type === "folder" ? "open folder " : "open file ";
        sendCommand(command + (item.path || ""));
        clearSuggestions();
    }

    function showPathSuggestions(items) {
        clearSuggestions();
        if (!items || !items.length) {
            return;
        }

        suggestionsPanel.removeAttr("hidden");
        suggestionsPanel.data("items", items);
        suggestionsPanel.append($("<div>").addClass("suggestions-header").text("Best matches"));

        items.forEach(function (item, index) {
            var suggestion = $("<div>").addClass("suggestion-item");
            if (index === 0) {
                suggestion.addClass("suggestion-top");
            }

            var main = $("<div>").addClass("suggestion-main");
            var name = $("<div>").addClass("suggestion-name").text(item.name || item.path || "Item");
            var path = $("<div>").addClass("suggestion-path").text(item.path || "");
            main.append(name, path);

            var type = $("<div>").addClass("suggestion-type").text(item.type || "item");
            if (index === 0) {
                type.text("Best match");
            }

            suggestion.append(main, type);
            suggestion.on("click", function () {
                openSuggestion(item);
            });
            suggestionsPanel.append(suggestion);
        });
    }

    function openFirstSuggestion() {
        var firstSuggestion = suggestionsPanel.find(".suggestion-item").first();
        if (!firstSuggestion.length) {
            return false;
        }

        var itemIndex = firstSuggestion.index() - 1;
        var items = suggestionsPanel.data("items") || [];
        if (items[itemIndex]) {
            openSuggestion(items[itemIndex]);
            return true;
        }
        return false;
    }

    function handleResponse(response) {
        chatHistory.find(".thinking-message").last().remove();

        if (!response || !response.message) {
            addMessage("Astra", "I could not read that response.", "astra-message");
            if (pendingVoiceReply) {
                speak("I could not read that response.");
                pendingVoiceReply = false;
            }
            return;
        }

        if (response.action === "search_results" && response.suggestions && response.suggestions.length) {
            showPathSuggestions(response.suggestions);
        }

        addMessage("Astra", response.message, response.ok ? "astra-message" : "error-message");
        if (pendingVoiceReply) {
            var afterSpeaking = FOLLOWUP_LISTEN_ACTIONS.has(response.action) ? beginCommandCapture : null;
            speak(cleanForSpeech(response.speech || response.message), afterSpeaking);
            pendingVoiceReply = false;
        }
    }

    var streamingMessage = null;
    var typingCursor = null;

    function beginStreamingReply() {
        streamingMessage = null;
        addMessage("Astra", "", "thinking-message");
        streamingMessage = chatHistory.find(".thinking-message").last();
        streamingMessage.find("span").text("");

        sendButton.prop("hidden", true);
        stopButton.prop("hidden", false);

        if (typingCursor) {
            clearInterval(typingCursor);
        }

        typingCursor = setInterval(function () {
            if (!streamingMessage || !streamingMessage.length) {
                clearInterval(typingCursor);
                typingCursor = null;
                return;
            }

            var current = streamingMessage.find("span").text() || "";
            if (current.indexOf("▍") === -1) {
                streamingMessage.find("span").append("▍");
            } else {
                streamingMessage.find("span").text(current.replace(/▍$/, ""));
            }
            chatHistory.scrollTop(chatHistory[0].scrollHeight);
        }, 500);
    }

    function updateStreamingReply(chunk) {
        if (!chunk) {
            return;
        }

        if (!streamingMessage) {
            beginStreamingReply();
        }

        var current = streamingMessage.find("span").text() || "";
        var cleaned = current.replace(/▍$/, "");
        streamingMessage.find("span").text(cleaned + chunk);
        chatHistory.scrollTop(chatHistory[0].scrollHeight);
    }

    function finalizeStreamingReply(message, ok, action, speech) {
        if (typingCursor) {
            clearInterval(typingCursor);
            typingCursor = null;
        }

        stopButton.prop("hidden", true);
        sendButton.prop("hidden", !chatbox.val().trim());

        if (!streamingMessage) {
            addMessage("Astra", message || "", ok ? "astra-message" : "error-message");
        } else {
            streamingMessage.removeClass("thinking-message").addClass(ok ? "astra-message" : "error-message");
            streamingMessage.find("span").text(message || "");
            streamingMessage = null;
        }

        if (pendingVoiceReply) {
            // Astra asked a follow-up question (e.g. "tell me the song name") and is
            // waiting on a spoken answer - go straight into command capture once she's
            // done talking instead of falling back to ambient wake-word listening, so
            // the user doesn't have to say "Astra" again just to answer her.
            var afterSpeaking = FOLLOWUP_LISTEN_ACTIONS.has(action) ? beginCommandCapture : null;
            // Some replies (e.g. a screenshot's full file path) read awkwardly aloud
            // verbatim - "speech" is an optional, cleaner spoken-only alternative to
            // the displayed message text.
            speak(cleanForSpeech(speech || message), afterSpeaking);
            pendingVoiceReply = false;
        }
    }

    function sendCommand(message, fromVoice) {
        clearSuggestions();
        addMessage("You", message, "user-message");
        pendingVoiceReply = !!fromVoice;

        if (message.toLowerCase() === "clear chat") {
            clearChat();
            if (pendingVoiceReply) {
                speak("Chat cleared.");
                pendingVoiceReply = false;
            }
            return;
        }

        if (window.eel && eel.processCommandStream) {
            beginStreamingReply();
            eel.processCommandStream(message);
        } else if (window.eel && eel.processCommand) {
            addMessage("Astra", "Thinking...", "thinking-message");
            eel.processCommand(message)(handleResponse);
        } else {
            addMessage("Astra", "The Python assistant bridge is not connected.", "error-message");
            if (pendingVoiceReply) {
                speak("The Python assistant bridge is not connected.");
                pendingVoiceReply = false;
            }
        }
    }

    function clearChat() {
        chatHistory.empty().append($("<p>").addClass("empty-state").text("No messages yet."));
        if (window.eel && eel.clearConversation) {
            eel.clearConversation();
        }
    }

    function loadAssistantStatus() {
        if (window.eel && eel.getAssistantStatus) {
            eel.getAssistantStatus()(function (response) {
                addMessage("Astra", response.message, response.ok ? "astra-message" : "error-message");
            });
        }
    }

    // Called from Python whenever a background poller (audio_route_service.py's
    // headphones-connect detection, battery_monitor_service.py's low-battery check,
    // etc.) wants Astra to say something unprompted. Not a response to anything the
    // user did, so - unlike finalizeStreamingReply() - this always speaks; it doesn't
    // depend on the private pendingVoiceReply flag that gates whether a normal
    // command reply gets spoken aloud.
    function onProactiveAnnouncement(message) {
        if (recognitionMode === "command_listening" || ttsSpeaking) {
            return; // don't interrupt an active interaction - the event is simply not re-announced
        }
        addMessage("Astra", message, "astra-message");
        speak(message, beginCommandCapture);
    }

    // Called from Python (gesture_service.py, via eel_bridge.py's _on_gesture) after
    // a hand gesture has already been acted on. Deliberately silent - no speak() call -
    // gestures are meant for quick, repeated physical control, and the actions
    // themselves already have their own native feedback (volume/brightness OSD,
    // screenshot flash, windows visibly hiding). A visible chat log entry stays
    // transparent without being disruptive.
    function onGestureAction(message) {
        addMessage("Astra", message, "astra-message");
    }

    function refreshStartupSoundToggle() {
        if (window.eel && eel.getStartupSoundEnabled) {
            eel.getStartupSoundEnabled()(function (enabled) {
                $("#startup-sound-toggle").prop("checked", !!enabled);
            });
        }
    }

    function loadOllamaModels() {
        if (window.eel && eel.getAvailableOllamaModels) {
            eel.getAvailableOllamaModels()(function (models) {
                var modelSelect = document.getElementById("ollama-model-select");
                if (!modelSelect) {
                    return;
                }

                modelSelect.innerHTML = "";
                if (!models || !models.length) {
                    var emptyOption = document.createElement("option");
                    emptyOption.textContent = "No models found";
                    emptyOption.value = "";
                    modelSelect.appendChild(emptyOption);
                    return;
                }

                models.forEach(function (modelName) {
                    var option = document.createElement("option");
                    option.value = modelName;
                    option.textContent = modelName;
                    modelSelect.appendChild(option);
                });

                if (window.eel && eel.getCurrentAiModel) {
                    eel.getCurrentAiModel()(function (currentModel) {
                        if (currentModel) {
                            modelSelect.value = currentModel;
                        }
                    });
                }
            });
        }
    }

    function updateAiModel(modelName) {
        if (!modelName) {
            return;
        }

        if (window.eel && eel.setAiModel) {
            eel.setAiModel(modelName);
        }
    }

    function getPreferredVoice() {
        var voices = window.speechSynthesis.getVoices ? window.speechSynthesis.getVoices() : [];
        if (!voices.length) {
            return null;
        }

        var preferredNames = ["Daniel", "Karen", "Samantha", "Alex", "Victoria", "Zira", "Susan", "Fred", "Rita", "Jenny", "Olivia", "James", "Moira", "Serena", "Anna"];
        var preferredVoice = null;

        preferredNames.some(function (name) {
            preferredVoice = voices.find(function (voice) {
                return voice && voice.name && voice.name.toLowerCase().indexOf(name.toLowerCase()) !== -1;
            });
            return !!preferredVoice;
        });

        if (preferredVoice) {
            return preferredVoice;
        }

        return voices.find(function (voice) {
            return voice && voice.lang && voice.lang.toLowerCase().indexOf("en") === 0 && !/(bad news|bahh|bells|boing|bubbles|cellos|wobble|siri)/i.test(voice.name);
        }) || null;
    }

    function cleanForSpeech(text) {
        return (text || "")
            .replace(/\n+/g, ". ")
            .replace(/^-+\s*/gm, "")
            .replace(/\s{2,}/g, " ")
            .trim();
    }

    function speak(text, onDone) {
        // Defaults to resuming ambient wake-word listening ("Hey Astra") once Astra is
        // done talking - callers expecting a direct spoken answer (e.g. a follow-up
        // question) can pass beginCommandCapture instead to skip needing the wake word.
        var afterSpeaking = onDone || startWakeListening;

        if (!window.speechSynthesis || !text) {
            afterSpeaking();
            return;
        }

        // Pause ambient wake-word listening while Astra is talking so it doesn't
        // pick up its own voice through the speakers and mistake it for a command.
        if (recognitionMode === "wake_listening" && recognition) {
            try { recognition.stop(); } catch (e) {}
        }

        var utterance = new SpeechSynthesisUtterance(text);
        utterance.lang = "en-US";
        utterance.rate = 0.95;
        utterance.pitch = 1.05;
        utterance.volume = 0.9;

        var preferredVoice = getPreferredVoice();
        if (preferredVoice) {
            utterance.voice = preferredVoice;
        }

        ttsSpeaking = true;
        utterance.onend = function () {
            ttsSpeaking = false;
            afterSpeaking();
        };
        utterance.onerror = function () {
            ttsSpeaking = false;
            afterSpeaking();
        };

        window.speechSynthesis.cancel();
        window.speechSynthesis.speak(utterance);
    }

    function whenVoicesReady(callback) {
        if (!window.speechSynthesis) {
            return;
        }

        var voices = window.speechSynthesis.getVoices();
        if (voices && voices.length) {
            callback();
            return;
        }

        // Chrome loads the voice list asynchronously; on first page load
        // getVoices() often returns empty, which silently falls back to a
        // default robotic voice. Wait for the real list before speaking.
        var settled = false;
        function onReady() {
            if (settled) {
                return;
            }
            settled = true;
            window.speechSynthesis.removeEventListener("voiceschanged", onReady);
            callback();
        }

        window.speechSynthesis.addEventListener("voiceschanged", onReady);
        window.setTimeout(onReady, 1500); // fallback if the event never fires
    }

    function speakIntro() {
        whenVoicesReady(function () {
            window.setTimeout(function () {
                speak("Hello! I am Astra. How may I help you today?");
            }, 600);
        });
    }

    function setupSpeechRecognition() {
        var SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
        if (!SpeechRecognition) {
            console.log("[Astra] SpeechRecognition is not supported in this browser");
            return;
        }

        recognition = new SpeechRecognition();
        recognition.lang = "en-US";
        recognition.interimResults = false;
        recognition.maxAlternatives = 1;

        recognition.onresult = function (event) {
            var lastResult = event.results[event.results.length - 1];
            var transcript = (lastResult[0].transcript || "").trim();

            if (recognitionMode === "wake_listening") {
                console.log("[Astra] heard (wake mode):", JSON.stringify(transcript));
                var match = wakeWordPattern.exec(transcript);
                if (!match) {
                    return; // ambient speech that wasn't the wake word - ignore it
                }

                var remainder = transcript.slice(match[0].length).trim();
                if (remainder) {
                    // wake word plus the command in the same breath, e.g. "hey astra what time is it"
                    notifyIfUnfocused(remainder);
                    showHome();
                    sendCommand(remainder, true);
                } else {
                    // bare wake word - acknowledge and listen for the actual command next
                    notifyIfUnfocused("Listening...");
                    beginCommandCapture();
                }
                return;
            }

            if (wakeWordPattern.test(transcript) && !transcript.replace(wakeWordPattern, "").trim()) {
                // We only reach this point when recognitionMode isn't "wake_listening", so a
                // bare "Astra" here is always a stray/misrouted result - either a repeated
                // wake word during command capture, or a delayed result from an old session
                // that arrived after recognitionMode had already drifted back to "idle" (the
                // async stop()/onend timing means this can land in either state, not just
                // "command_listening"). Never send the bare wake word itself to the AI as if
                // it were a real command - just (re)start listening for the actual one.
                console.log("[Astra] ignoring stray wake word outside wake_listening mode, mode was:", recognitionMode, JSON.stringify(transcript));
                beginCommandCapture();
                return;
            }

            showHome();
            chatbox.val(transcript);
            sendButton.prop("hidden", false);
            sendCommand(transcript, true);
            chatbox.val("");
            sendButton.prop("hidden", true);
        };

        recognition.onerror = function (event) {
            // "no-speech"/"aborted" fire constantly during ambient wake-word listening
            // whenever there's a pause - that's expected, log only, not a real error.
            console.log("[Astra] speech recognition error:", event.error, "mode:", recognitionMode);

            if (recognitionMode === "command_listening") {
                showHome();
                var message = "I could not hear clearly. Please try again or type your command.";
                addMessage("Astra", message, "error-message");
                speak(message);
            }
            if (event.error === "not-allowed" || event.error === "service-not-allowed") {
                var wasEnabled = wakeWordEnabled;
                wakeWordEnabled = false;
                if (wasEnabled) {
                    addMessage(
                        "Astra",
                        "Microphone access was denied, so wake-word listening (\"Hey Astra\") is " +
                        "off for this session. Allow microphone access for this site and reload to re-enable it.",
                        "error-message"
                    );
                }
            }
        };

        recognition.onend = function () {
            if (commandCaptureWatchdog) {
                clearTimeout(commandCaptureWatchdog);
                commandCaptureWatchdog = null;
            }
            if (switchingMode) {
                if (pendingCommandCapture) {
                    // The wake session has now genuinely stopped (confirmed by this real
                    // onend, not a guessed delay) - safe to start the command-capture
                    // session without risking an InvalidStateError race.
                    pendingCommandCapture = false;
                    switchingMode = false;
                    startCommandCaptureNow();
                    return;
                }
                // This onend came from some other deliberate stop() (e.g. the periodic
                // wake-listening refresh) - that caller's own setTimeout restarts things.
                // Ignore it here so we don't clobber that transition.
                return;
            }
            if (recognitionMode === "command_listening") {
                showHome();
            }
            recognitionMode = "idle";
            if (wakeWordEnabled && !ttsSpeaking) {
                startWakeListening();
            }
        };
    }

    function notifyIfUnfocused(message) {
        // Only bother with a native notification if the user is actually looking
        // elsewhere - if the Astra window already has focus, they can see the reply.
        if (document.hasFocus()) {
            return;
        }
        if (window.eel && eel.notifyWakeWord) {
            eel.notifyWakeWord(message);
        }
    }

    function startWakeListening() {
        if (!recognition || !wakeWordEnabled || recognitionMode === "command_listening" || switchingMode) {
            console.log("[Astra] startWakeListening() skipped - recognition:", !!recognition,
                "wakeWordEnabled:", wakeWordEnabled, "mode:", recognitionMode, "switchingMode:", switchingMode);
            return;
        }
        recognitionMode = "wake_listening";
        recognition.continuous = true;
        try {
            recognition.start();
            console.log("[Astra] wake-word listening started");
        } catch (e) {
            console.log("[Astra] recognition.start() threw (likely already running):", e.message);
        }
    }

    // Chrome's continuous SpeechRecognition can silently die - no "error" event, no "end"
    // event, nothing for the existing auto-restart logic to react to - just stops hearing
    // anything. Rather than chase the exact cause, periodically force a clean stop+restart
    // cycle so a silently-dead session can't stay dead for more than ~25s.
    function refreshWakeListening() {
        if (recognitionMode !== "wake_listening" || !recognition) {
            return;
        }
        console.log("[Astra] periodic wake-listening refresh");
        switchingMode = true;
        try {
            recognition.stop();
        } catch (e) {}
        try {
            recognition.abort();
        } catch (e) {}
        window.setTimeout(function () {
            switchingMode = false;
            recognitionMode = "idle";
            startWakeListening();
        }, 250);
    }

    window.setInterval(function () {
        if (recognitionMode === "wake_listening" && !ttsSpeaking) {
            refreshWakeListening();
        }
    }, 25000);

    function startCommandCaptureNow() {
        recognition.continuous = false;
        if (window.eel && eel.playAssistantSound) {
            eel.playAssistantSound();
        }
        showListening("Listening");
        try {
            recognition.start();
        } catch (e) {
            console.log("[Astra] command capture recognition.start() threw:", e.message);
            if (commandCaptureWatchdog) {
                clearTimeout(commandCaptureWatchdog);
                commandCaptureWatchdog = null;
            }
            recognitionMode = "idle";
            showHome();
            startWakeListening();
        }
    }

    function beginCommandCapture() {
        var wasWakeListening = recognitionMode === "wake_listening";
        recognitionMode = "command_listening";

        // Safety net covering the whole transition (waiting for the old session to stop,
        // plus actually listening): if nothing - no result, error, or end event - happens
        // in time (a known Chrome flakiness), recognitionMode would otherwise stay stuck at
        // "command_listening" forever, which makes startWakeListening() bail out on every
        // subsequent wake word. Force a reset if that happens.
        if (commandCaptureWatchdog) {
            clearTimeout(commandCaptureWatchdog);
        }
        commandCaptureWatchdog = window.setTimeout(function () {
            commandCaptureWatchdog = null;
            if (recognitionMode !== "command_listening") {
                return;
            }
            console.log("[Astra] command capture watchdog: stuck transitioning, forcing reset");
            switchingMode = false;
            pendingCommandCapture = false;
            recognitionMode = "idle";
            try { recognition.abort(); } catch (e) {}
            showHome();
            startWakeListening();
        }, 8000);

        if (wasWakeListening) {
            // recognition.stop() is asynchronous - wait for the real onend event to confirm
            // the old session actually stopped before starting the next one. A fixed delay
            // here previously raced with slow stops and threw InvalidStateError, silently
            // falling back to wake mode instead of actually capturing the command.
            switchingMode = true;
            pendingCommandCapture = true;
            try {
                recognition.stop();
            } catch (e) {
                // stop() itself failed (already stopped) - onend may never fire for it,
                // so don't wait; start the command session directly.
                switchingMode = false;
                pendingCommandCapture = false;
                startCommandCaptureNow();
            }
            return;
        }

        startCommandCaptureNow();
    }

    startTextAnimation(".text", {
        loop: true,
        sync: true,
        in: {
            effect: "bounceIn"
        },
        out: {
            effect: "bounceOut"
        }
    });

    if (window.SiriWave) {
        wave = new SiriWave({
            container: document.getElementById("siri-container"),
            width: Math.min(window.innerWidth - 32, 800),
            height: 200,
            style: "ios9",
            amplitude: 1.5,
            speed: 0.3,
            autostart: true,
            color: "#FFD700"
        });
        $(window).on("resize", resizeWave);
    }

    startTextAnimation(".siri-message", {
        loop: true,
        sync: true,
        in: {
            effect: "fadeInUp",
            sync: true,
        },
        out: {
            effect: "fadeOutUp",
            sync: true,
        },

    });

    chatbox.on("input", function () {
        if (stopButton.is(":hidden")) {
            sendButton.prop("hidden", !chatbox.val().trim());
        }
    });

    chatbox.on("keydown", function (event) {
        if (event.key === "Enter" && chatbox.val().trim()) {
            if (suggestionsPanel.is(":visible") && openFirstSuggestion()) {
                chatbox.val("");
                sendButton.prop("hidden", true);
                return;
            }
            sendButton.trigger("click");
        }
    });

    sendButton.click(function () {
        var message = chatbox.val().trim();
        if (!message) {
            return;
        }

        if (suggestionsPanel.is(":visible") && openFirstSuggestion()) {
            chatbox.val("");
            sendButton.prop("hidden", true);
            return;
        }

        sendCommand(message);
        chatbox.val("");
        sendButton.prop("hidden", true);
    });

    stopButton.click(function () {
        if (window.eel && eel.stopGeneration) {
            eel.stopGeneration();
        }
    });

    micButton.click(function () {
        if (window.speechSynthesis) {
            window.speechSynthesis.cancel();
        }

        if (recognition) {
            beginCommandCapture();
        } else {
            if (window.eel && eel.playAssistantSound) {
                eel.playAssistantSound();
            }
            showListening("Listening");
            setTimeout(function () {
                showHome();
                var message = "Voice recognition is not available in this browser. Type a command instead.";
                addMessage("Astra", message, "error-message");
                speak(message);
            }, 1600);
        }
    });

    cancelListenButton.click(function () {
        if (window.speechSynthesis) {
            window.speechSynthesis.cancel();
        }
        cancelCommandCapture();
    });

    chatButton.click(function () {
        chatSidebar.toggleClass("is-open");
    });

    newChatButton.click(function () {
        clearChat();
        addMessage("Astra", "Started a new chat.", "astra-message");
    });

    if (navigator.permissions && navigator.permissions.query) {
        navigator.permissions.query({ name: "microphone" }).then(function (status) {
            console.log("[Astra] microphone permission state:", status.state);
        }).catch(function (err) {
            console.log("[Astra] could not query microphone permission:", err.message);
        });
    }

    setupSpeechRecognition();
    startWakeListening();
    loadAssistantStatus();
    loadOllamaModels();
    refreshStartupSoundToggle();
    speakIntro();

    // Eel launches its app-mode Chrome window via a plain subprocess call, which on
    // macOS does not automatically steal focus from whatever launched it (a terminal
    // or IDE) - called from here, as soon as the page is ready, rather than from the
    // Python side on a blind delay, since this is the actual signal that the window
    // exists and is ready to be activated.
    if (window.eel && eel.bringAstraToFront) {
        eel.bringAstraToFront();
    }

    window.eel = window.eel || {};
    eel.expose(updateStreamingReply);
    eel.expose(finalizeStreamingReply);
    eel.expose(showPathSuggestions);
    eel.expose(onProactiveAnnouncement);
    eel.expose(onGestureAction);

    $(document).on("change", "#ollama-model-select", function () {
        updateAiModel($(this).val());
    });

    $(document).on("change", "#startup-sound-toggle", function () {
        if (window.eel && eel.setStartupSoundEnabled) {
            eel.setStartupSoundEnabled($(this).is(":checked"));
        }
    });

});
