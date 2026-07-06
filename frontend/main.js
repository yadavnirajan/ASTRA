$(document).ready(function () {
    var chatHistory = $("#ChatHistory");
    var chatbox = $("#chatbox");
    var sendButton = $("#SendBtn");
    var stopButton = $("#StopBtn");
    var micButton = $("#MicBtn");
    var chatButton = $("#ChatBtn");
    var newChatButton = $("#NewChatBtn");
    var chatSidebar = $("#ChatSidebar");
    var siriMessage = $(".siri-message");
    var wave = null;
    var recognition = null;
    var suggestionsPanel = $("#suggestions-panel");
    var pendingVoiceReply = false;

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
    }

    function showListening(message) {
        siriMessage.text(message || "Listening");
        $("#oval").attr("hidden", true);
        $("#SiriWave").attr("hidden", false);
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
            speak(cleanForSpeech(response.message));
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

    function finalizeStreamingReply(message, ok) {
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
            speak(cleanForSpeech(message));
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

    function speak(text) {
        if (!window.speechSynthesis || !text) {
            return;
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
            return;
        }

        recognition = new SpeechRecognition();
        recognition.lang = "en-US";
        recognition.interimResults = false;
        recognition.maxAlternatives = 1;

        recognition.onresult = function (event) {
            var transcript = event.results[0][0].transcript;
            showHome();
            chatbox.val(transcript);
            sendButton.prop("hidden", false);
            sendCommand(transcript, true);
            chatbox.val("");
            sendButton.prop("hidden", true);
        };

        recognition.onerror = function () {
            showHome();
            var message = "I could not hear clearly. Please try again or type your command.";
            addMessage("Astra", message, "error-message");
            speak(message);
        };

        recognition.onend = showHome;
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

        if (window.eel && eel.playAssistantSound) {
            eel.playAssistantSound();
        }
        showListening("Listening");

        if (recognition) {
            recognition.start();
        } else {
            setTimeout(function () {
                showHome();
                var message = "Voice recognition is not available in this browser. Type a command instead.";
                addMessage("Astra", message, "error-message");
                speak(message);
            }, 1600);
        }
    });

    chatButton.click(function () {
        chatSidebar.toggleClass("is-open");
    });

    newChatButton.click(function () {
        clearChat();
        addMessage("Astra", "Started a new chat.", "astra-message");
    });

    setupSpeechRecognition();
    loadAssistantStatus();
    loadOllamaModels();
    speakIntro();

    window.eel = window.eel || {};
    eel.expose(updateStreamingReply);
    eel.expose(finalizeStreamingReply);
    eel.expose(showPathSuggestions);

    $(document).on("change", "#ollama-model-select", function () {
        updateAiModel($(this).val());
    });

});
