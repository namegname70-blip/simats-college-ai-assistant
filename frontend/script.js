const chatForm = document.getElementById("chat-form");
const questionInput = document.getElementById("question");
const chatBox = document.getElementById("chat-box");
const sendButton = document.getElementById("send-button");

const API_URL = "http://127.0.0.1:8000/ask";

function addMessage(message, sender) {
    const messageElement = document.createElement("div");

    messageElement.classList.add(
        "message",
        sender === "user" ? "user-message" : "bot-message"
    );

    messageElement.textContent = message;
    chatBox.appendChild(messageElement);

    chatBox.scrollTop = chatBox.scrollHeight;

    return messageElement;
}

chatForm.addEventListener("submit", async function(event) {
    event.preventDefault();

    const question = questionInput.value.trim();

    if (!question) return;

    addMessage(question, "user");

    questionInput.value = "";
    sendButton.disabled = true;
    sendButton.textContent = "Wait...";

    const loadingMessage = addMessage(
        "Thinking...",
        "bot"
    );

    try {
        const response = await fetch(API_URL, {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                question: question
            })
        });

        if (!response.ok) {
            throw new Error("Server error: " + response.status);
        }

        const data = await response.json();

        loadingMessage.textContent =
            data.answer || "No answer received.";

    } catch (error) {
        loadingMessage.textContent =
            "Unable to connect to the server. Please try again.";

        console.error("Chat error:", error);

    } finally {
        sendButton.disabled = false;
        sendButton.textContent = "Send";
        questionInput.focus();
    }
});