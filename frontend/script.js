// ========================================
// SMARTDOCS AI - FRONTEND JAVASCRIPT
// ========================================

document.addEventListener("DOMContentLoaded", function () {
    const API_BASE_URL = "http://127.0.0.1:8000";

    function createSessionId() {
        if (window.crypto && typeof window.crypto.randomUUID === "function") {
            return window.crypto.randomUUID();
        }
        return "session-" + Date.now() + "-" + Math.random().toString(16).slice(2);
    }

    let sessionId = createSessionId();

    const chatMessages = document.getElementById("chat-messages");
    const welcomeScreen = document.getElementById("welcome-screen");
    const questionInput = document.getElementById("question-input");
    const sendBtn = document.getElementById("send-btn");
    const uploadBtn = document.getElementById("upload-btn");
    const uploadInput = document.getElementById("pdf-upload");
    const uploadStatus = document.getElementById("upload-status");
    const newChatBtn = document.getElementById("new-chat-btn");
    const documentList = document.getElementById("document-list");

    const required = {
        chatMessages,
        welcomeScreen,
        questionInput,
        sendBtn,
        uploadBtn,
        uploadInput,
        uploadStatus,
        newChatBtn,
        documentList
    };

    const missing = Object.entries(required)
        .filter((entry) => !entry[1])
        .map((entry) => entry[0]);

    if (missing.length > 0) {
        console.error("Missing HTML elements:", missing.join(", "));
        return;
    }

    if (typeof marked !== "undefined") {
        marked.setOptions({ gfm: true, breaks: true });
    }

    function addMessage(role, content, sources) {
        const safeSources = Array.isArray(sources) ? sources : [];
        welcomeScreen.style.display = "none";

        const messageDiv = document.createElement("div");

        if (role === "user") {
            messageDiv.className = "chat-message user-message";
            messageDiv.textContent = content;
        } else {
            messageDiv.className = "chat-message ai-message";

            let htmlContent = typeof marked !== "undefined"
                ? marked.parse(content || "")
                : (content || "").replace(/\n/g, "<br>");

            if (typeof DOMPurify !== "undefined") {
                htmlContent = DOMPurify.sanitize(htmlContent);
            }

            messageDiv.innerHTML = htmlContent;

            if (typeof hljs !== "undefined") {
                messageDiv.querySelectorAll("pre code").forEach(function (block) {
                    hljs.highlightElement(block);
                });
            }

            addCopyButtons(messageDiv);

            if (safeSources.length > 0) {
                const sourceDiv = document.createElement("div");
                sourceDiv.className = "source-references";

                const heading = document.createElement("strong");
                heading.textContent = "Sources:";
                sourceDiv.appendChild(heading);

                safeSources.forEach(function (source) {
                    const p = document.createElement("p");
                    p.textContent = source.filename + " - Chunk " + source.chunk_index;
                    sourceDiv.appendChild(p);
                });

                messageDiv.appendChild(sourceDiv);
            }
        }

        chatMessages.appendChild(messageDiv);
        chatMessages.scrollTop = chatMessages.scrollHeight;
    }

    function addCopyButtons(container) {
        container.querySelectorAll("pre").forEach(function (pre) {
            const button = document.createElement("button");
            button.type = "button";
            button.className = "copy-code-btn";
            button.textContent = "Copy Code";

            button.addEventListener("click", async function () {
                const code = pre.querySelector("code");
                if (!code) return;

                try {
                    await navigator.clipboard.writeText(code.innerText);
                    button.textContent = "Copied!";
                    setTimeout(function () {
                        button.textContent = "Copy Code";
                    }, 2000);
                } catch (err) {
                    console.error("Copy error:", err);
                    button.textContent = "Copy failed";
                }
            });

            pre.parentNode.insertBefore(button, pre);
        });
    }

    function showLoading() {
        hideLoading();
        const loadingDiv = document.createElement("div");
        loadingDiv.id = "loading-indicator";
        loadingDiv.className = "chat-message ai-message";
        loadingDiv.textContent = "SmartDocs AI is thinking...";
        chatMessages.appendChild(loadingDiv);
        chatMessages.scrollTop = chatMessages.scrollHeight;
    }

    function hideLoading() {
        const loadingDiv = document.getElementById("loading-indicator");
        if (loadingDiv) loadingDiv.remove();
    }

    async function sendMessage() {
        const question = questionInput.value.trim();
        if (!question) return;

        addMessage("user", question);
        questionInput.value = "";
        sendBtn.disabled = true;
        showLoading();

        try {
            const response = await fetch(API_BASE_URL + "/ask", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ question: question, session_id: sessionId })
            });

            const data = await response.json().catch(function () { return {}; });
            hideLoading();

            if (!response.ok) {
                addMessage("assistant", data.detail || "Request failed (" + response.status + ").");
                return;
            }

            addMessage("assistant", data.answer || "", data.source_references || []);
        } catch (error) {
            hideLoading();
            console.error("Chat error:", error);
            addMessage("assistant", "Cannot connect to backend. Please check FastAPI, CORS, and Ollama.");
        } finally {
            sendBtn.disabled = false;
            questionInput.focus();
        }
    }

    async function deleteDocument(filename) {
        try {
            const response = await fetch(
                API_BASE_URL + "/documents/" + encodeURIComponent(filename),
                { method: "DELETE" }
            );
            const data = await response.json().catch(function () { return {}; });

            if (!response.ok) {
                uploadStatus.textContent = data.detail || "Delete failed.";
                return;
            }

            uploadStatus.textContent = "Deleted: " + filename;
            await loadDocuments();
        } catch (error) {
            console.error("Delete error:", error);
            uploadStatus.textContent = "Error deleting document.";
        }
    }

    function renderDocuments(docs) {
        documentList.innerHTML = "";

        (docs || []).forEach(function (doc) {
            const filename = typeof doc === "string" ? doc : doc.filename;
            const li = document.createElement("li");

            const nameSpan = document.createElement("span");
            nameSpan.textContent = filename;

            const delBtn = document.createElement("button");
            delBtn.type = "button";
            delBtn.className = "delete-doc-btn";
            delBtn.textContent = "Delete";
            delBtn.addEventListener("click", function () {
                deleteDocument(filename);
            });

            li.appendChild(nameSpan);
            li.appendChild(delBtn);
            documentList.appendChild(li);
        });
    }

    async function loadDocuments() {
        try {
            const response = await fetch(API_BASE_URL + "/documents");
            if (!response.ok) return;
            const data = await response.json();
            renderDocuments(data.documents || []);
        } catch (error) {
            console.error("Load documents error:", error);
        }
    }

    async function uploadPdf(file) {
        if (!file) return;

        uploadBtn.disabled = true;
        uploadStatus.textContent = "Uploading " + file.name + "...";

        try {
            const formData = new FormData();
            formData.append("file", file);

            const response = await fetch(API_BASE_URL + "/upload-pdf", {
                method: "POST",
                body: formData
            });

            const data = await response.json().catch(function () { return {}; });
            if (!response.ok) {
                uploadStatus.textContent = data.detail || "Upload failed.";
                return;
            }

            uploadStatus.textContent = "Uploaded: " + file.name + " (" + data.total_chunks + " chunks)";
            await loadDocuments();
        } catch (error) {
            console.error("Upload error:", error);
            uploadStatus.textContent = "Upload error. Check backend connection.";
        } finally {
            uploadInput.value = "";
            uploadBtn.disabled = false;
        }
    }

    async function loadHistory() {
        try {
            const response = await fetch(
                API_BASE_URL + "/history?session_id=" + encodeURIComponent(sessionId)
            );
            if (!response.ok) return;
            const data = await response.json();
            const items = (data.history || []).slice().reverse();

            items.forEach(function (entry) {
                if (entry.question) addMessage("user", entry.question);
                if (entry.answer) addMessage("assistant", entry.answer);
            });
        } catch (error) {
            console.error("Load history error:", error);
        }
    }

    function startNewChat() {
        sessionId = createSessionId();
        chatMessages.querySelectorAll(".chat-message").forEach(function (el) {
            el.remove();
        });
        welcomeScreen.style.display = "";
        uploadStatus.textContent = "";
        questionInput.value = "";
        questionInput.focus();
    }

    // EVENT LISTENERS
    sendBtn.addEventListener("click", sendMessage);

    questionInput.addEventListener("keydown", function (e) {
        if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            sendMessage();
        }
    });

    uploadBtn.addEventListener("click", function () {
        uploadInput.click();
    });

    uploadInput.addEventListener("change", function (e) {
        const file = e.target.files && e.target.files[0];
        uploadPdf(file);
    });

    newChatBtn.addEventListener("click", startNewChat);

    // INITIAL LOAD
    loadDocuments();
    loadHistory();
});