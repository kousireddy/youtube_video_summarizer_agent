// Global State Variables
let currentVideoId = null;
let ytPlayer = null;
let ytPlayerReady = false;

// Determine API Server URL.
// If the frontend is served from localhost:8000, use relative requests.
// If the frontend is loaded from file:// or another host, explicitly target the backend on port 8000.
const API_BASE_URL = (window.location.protocol === "file:" || !window.location.hostname)
    ? "http://localhost:8000"
    : (window.location.port === "8000" ? "" : `${window.location.protocol}//${window.location.hostname}:8000`);

// Initialize when DOM is fully loaded
document.addEventListener("DOMContentLoaded", () => {
    initApiKey();
    initEventListeners();
});

// 1. API Key management
function initApiKey() {
    const savedKey = localStorage.getItem("groq_api_key");
    if (savedKey) {
        document.getElementById("groq-key-input").value = savedKey;
    }
    toggleWarningBanner(false);
}

function getApiKey() {
    const keyInput = document.getElementById("groq-key-input").value;
    return keyInput ? keyInput.trim() : (localStorage.getItem("groq_api_key") || "");
}

function saveApiKey() {
    const keyInput = document.getElementById("groq-key-input").value.trim();
    if (keyInput) {
        localStorage.setItem("groq_api_key", keyInput);
        showToast("API Key saved successfully!", "success");
    } else {
        localStorage.removeItem("groq_api_key");
        showToast("API Key cleared. Using backend .env key.", "info");
    }
    toggleWarningBanner(false);
}

function toggleWarningBanner(show) {
    const banner = document.getElementById("api-warning-banner");
    if (banner) {
        if (show) {
            banner.classList.remove("hidden");
        } else {
            banner.classList.add("hidden");
        }
    }
}

// 2. Event Listeners setup
function initEventListeners() {
    // Save API key
    document.getElementById("save-key-btn").addEventListener("click", saveApiKey);
    document.getElementById("groq-key-input").addEventListener("keypress", (e) => {
        if (e.key === "Enter") saveApiKey();
    });

    // Summarize button click
    document.getElementById("summarize-btn").addEventListener("click", handleSummarize);
    document.getElementById("youtube-url-input").addEventListener("keypress", (e) => {
        if (e.key === "Enter") handleSummarize();
    });

    // Chat events
    document.getElementById("chat-send-btn").addEventListener("click", handleSendMessage);
    document.getElementById("chat-input").addEventListener("keypress", (e) => {
        if (e.key === "Enter") handleSendMessage();
    });

    // Copy summary clipboard
    document.getElementById("copy-summary-btn").addEventListener("click", copySummaryToClipboard);
}

// 3. YouTube Player API Setup
// Called automatically by the YouTube IFrame API script when it loads
window.onYouTubeIframeAPIReady = function() {
    // API loaded, ready to build players
    ytPlayerReady = true;
};

function loadYoutubeVideoIntoPlayer(videoId) {
    if (!ytPlayerReady) {
        // Retry shortly if API isn't fully loaded
        setTimeout(() => loadYoutubeVideoIntoPlayer(videoId), 500);
        return;
    }

    try {
        if (ytPlayer) {
            ytPlayer.destroy();
        }
        
        ytPlayer = new YT.Player('yt-player', {
            height: '100%',
            width: '100%',
            videoId: videoId,
            playerVars: {
                'playsinline': 1,
                'modestbranding': 1,
                'rel': 0,
                'origin': window.location.origin
            },
            events: {
                'onReady': onPlayerReady,
                'onError': (e) => console.error("YT Player Error:", e)
            }
        });
    } catch (e) {
        console.error("Failed to load YouTube Player:", e);
    }
}

function onPlayerReady(event) {
    // Player loaded and ready
}

// Global seek function so the dynamically generated links can invoke it
window.seekToTimestamp = function(timestampStr) {
    if (!ytPlayer || typeof ytPlayer.seekTo !== 'function') {
        showToast("Player is not ready yet.", "warning");
        return;
    }
    
    const seconds = timestampToSeconds(timestampStr);
    ytPlayer.seekTo(seconds, true);
    ytPlayer.playVideo();
    showToast(`Jumped to ${timestampStr}`, "info");
};

// Helper: Convert MM:SS or HH:MM:SS to total seconds
function timestampToSeconds(timeStr) {
    const parts = timeStr.split(':').map(Number);
    if (parts.length === 2) {
        // MM:SS
        return parts[0] * 60 + parts[1];
    } else if (parts.length === 3) {
        // HH:MM:SS
        return parts[0] * 3600 + parts[1] * 60 + parts[2];
    }
    return 0;
}

// Helper: Convert markdown timestamp tags to clickable links
function formatTimestampLinks(htmlContent) {
    // Regex matches [MM:SS] or [HH:MM:SS] (e.g. [02:15] or [01:10:05])
    const regex = /\[((?:\d{1,2}:)?\d{2}:\d{2})\]/g;
    return htmlContent.replace(regex, (match, timeStr) => {
        return `<a href="#" class="timestamp-link" onclick="seekToTimestamp('${timeStr}'); return false;"><i class="fa-solid fa-circle-play" style="font-size: 10px; margin-right: 4px;"></i>${timeStr}</a>`;
    });
}

// 4. Summarize Action Handler
async function handleSummarize() {
    const url = document.getElementById("youtube-url-input").value.trim();
    if (!url) {
        showToast("Please enter a YouTube video URL.", "warning");
        return;
    }

    const apiKey = getApiKey();

    // Prepare loading state UI
    const loader = document.getElementById("global-loader");
    const loaderStatus = document.getElementById("loader-status");
    const loaderSubstatus = document.getElementById("loader-substatus");
    const emptyState = document.getElementById("empty-state");
    const dashboard = document.getElementById("dashboard");

    emptyState.classList.add("hidden");
    dashboard.classList.add("hidden");
    loader.classList.remove("hidden");

    // Dynamic fake progress steps to keep the user engaged
    const progressSteps = [
        { status: "Extracting video ID...", sub: "Parsing YouTube URL parameters" },
        { status: "Fetching video metadata...", sub: "Requesting oEmbed information" },
        { status: "Downloading transcript...", sub: "Retrieving captions from YouTube servers" },
        { status: "Initializing summarizer chain...", sub: "Configuring LangChain orchestration pipelines" },
        { status: "Generating summary with Groq...", sub: "Engaging LLM models to analyze content structure" },
        { status: "Building RAG semantic database...", sub: "Chunking text and creating local FAISS vector stores" }
    ];

    let currentStep = 0;
    const progressInterval = setInterval(() => {
        if (currentStep < progressSteps.length - 1) {
            currentStep++;
            loaderStatus.innerText = progressSteps[currentStep].status;
            loaderSubstatus.innerText = progressSteps[currentStep].sub;
        }
    }, 3500);

    try {
        loaderStatus.innerText = progressSteps[0].status;
        loaderSubstatus.innerText = progressSteps[0].sub;

        const response = await fetch(`${API_BASE_URL}/api/summarize`, {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                url: url,
                api_key: apiKey
            })
        });

        clearInterval(progressInterval);

        if (!response.ok) {
            let errMsg = "Failed to generate video summary.";
            try {
                const errData = await response.json();
                errMsg = errData.detail || errMsg;
            } catch (jsonErr) {
                try {
                    const text = await response.text();
                    // If it's a HTML error page (like from Uvicorn/FastAPI), strip tags or show a generic error
                    if (text.includes("<!DOCTYPE html>") || text.includes("<html")) {
                        errMsg = `Server Error (${response.status}): The backend encountered an unhandled exception.`;
                    } else {
                        errMsg = text || errMsg;
                    }
                } catch (textErr) {
                    errMsg = response.statusText || errMsg;
                }
            }
            throw new Error(errMsg);
        }

        const data = await response.json();
        
        // Success
        currentVideoId = data.video_id;
        
        // Update Video Info
        document.getElementById("video-title").innerText = data.metadata.title;
        document.getElementById("video-author").innerText = data.metadata.author_name;
        document.getElementById("video-duration").innerText = data.metadata.duration;
        
        // Load YouTube Player
        loadYoutubeVideoIntoPlayer(currentVideoId);

        // Render Summary Markdown
        const rawMarkdown = data.summary;
        let htmlSummary = marked.parse(rawMarkdown);
        // Transform timestamps in summary
        htmlSummary = formatTimestampLinks(htmlSummary);
        
        const summaryContentEl = document.getElementById("summary-content");
        summaryContentEl.innerHTML = htmlSummary;
        
        // Cache the raw summary on the element for copying
        summaryContentEl.setAttribute("data-raw-summary", rawMarkdown);

        // Reset Q&A Chat history for the new video
        resetChatHistory();

        // Switch layouts
        loader.classList.add("hidden");
        dashboard.classList.remove("hidden");
        showToast("Video summarized successfully!", "success");

    } catch (e) {
        clearInterval(progressInterval);
        loader.classList.add("hidden");
        emptyState.classList.remove("hidden");
        showToast(e.message, "error");
        console.error(e);
    }
}

// 5. Chat QA Action Handler
async function handleSendMessage() {
    const inputEl = document.getElementById("chat-input");
    const question = inputEl.value.trim();
    if (!question) return;

    if (!currentVideoId) {
        showToast("Please load and summarize a video first.", "warning");
        return;
    }

    const apiKey = getApiKey();

    // Add user message to UI
    appendChatMessage("user", question);
    inputEl.value = "";

    // Show bot typing indicator
    const typingIndicator = appendTypingIndicator();

    try {
        const response = await fetch(`${API_BASE_URL}/api/ask`, {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                video_id: currentVideoId,
                question: question,
                api_key: apiKey
            })
        });

        // Remove typing indicator
        typingIndicator.remove();

        if (!response.ok) {
            let errMsg = "Failed to get an answer.";
            try {
                const errData = await response.json();
                errMsg = errData.detail || errMsg;
            } catch (jsonErr) {
                try {
                    const text = await response.text();
                    if (text.includes("<!DOCTYPE html>") || text.includes("<html")) {
                        errMsg = `Server Error (${response.status}): The backend encountered an unhandled exception.`;
                    } else {
                        errMsg = text || errMsg;
                    }
                } catch (textErr) {
                    errMsg = response.statusText || errMsg;
                }
            }
            throw new Error(errMsg);
        }

        const data = await response.json();
        
        // Add bot response to UI
        appendChatMessage("bot", data.answer, data.sources);

    } catch (e) {
        typingIndicator.remove();
        appendChatMessage("bot", `Error: ${e.message}. Please try again.`);
        console.error(e);
    }
}

// Chat UI Helpers
function resetChatHistory() {
    const container = document.getElementById("chat-messages-container");
    container.innerHTML = `
        <div class="message system-message">
            <div class="message-icon"><i class="fa-solid fa-robot"></i></div>
            <div class="message-content">
                <p>Hi! I've loaded and analyzed the video transcript. You can ask me any question about the video content, and I will search the transcript and answer you with relevant timestamps.</p>
            </div>
        </div>
    `;
}

function appendChatMessage(sender, text, sources = []) {
    const container = document.getElementById("chat-messages-container");
    const messageEl = document.createElement("div");
    messageEl.className = `message ${sender}-message`;

    const iconEl = document.createElement("div");
    iconEl.className = "message-icon";
    iconEl.innerHTML = sender === "user" ? '<i class="fa-solid fa-user"></i>' : '<i class="fa-solid fa-robot"></i>';

    const contentEl = document.createElement("div");
    contentEl.className = "message-content";

    // Format Markdown if bot
    if (sender === "bot") {
        let formattedAnswer = marked.parse(text);
        formattedAnswer = formatTimestampLinks(formattedAnswer);
        contentEl.innerHTML = formattedAnswer;

        // Render sources if any exist
        if (sources && sources.length > 0) {
            const sourcesDiv = document.createElement("div");
            sourcesDiv.className = "sources-container";
            
            sources.forEach(src => {
                const badge = document.createElement("span");
                badge.className = "source-badge";
                badge.innerHTML = `<i class="fa-solid fa-circle-play"></i> ${src.timestamp}`;
                badge.addEventListener("click", () => {
                    seekToTimestamp(src.timestamp);
                });
                sourcesDiv.appendChild(badge);
            });
            contentEl.appendChild(sourcesDiv);
        }
    } else {
        // Plain text for user message
        const p = document.createElement("p");
        p.innerText = text;
        contentEl.appendChild(p);
    }

    messageEl.appendChild(iconEl);
    messageEl.appendChild(contentEl);
    container.appendChild(messageEl);

    // Scroll to bottom
    container.scrollTop = container.scrollHeight;
}

function appendTypingIndicator() {
    const container = document.getElementById("chat-messages-container");
    const messageEl = document.createElement("div");
    messageEl.className = "message bot-message typing-indicator-msg";

    const iconEl = document.createElement("div");
    iconEl.className = "message-icon";
    iconEl.innerHTML = '<i class="fa-solid fa-robot"></i>';

    const contentEl = document.createElement("div");
    contentEl.className = "message-content";
    contentEl.innerHTML = `<p><i class="fa-solid fa-ellipsis fa-bounce"></i> Thinking...</p>`;

    messageEl.appendChild(iconEl);
    messageEl.appendChild(contentEl);
    container.appendChild(messageEl);
    container.scrollTop = container.scrollHeight;

    return messageEl;
}

// 6. Utility Functions
function copySummaryToClipboard() {
    const summaryContentEl = document.getElementById("summary-content");
    const rawMarkdown = summaryContentEl.getAttribute("data-raw-summary") || summaryContentEl.innerText;
    
    navigator.clipboard.writeText(rawMarkdown).then(() => {
        showToast("Summary copied to clipboard!", "success");
    }).catch(err => {
        console.error("Clipboard copy failed:", err);
        showToast("Failed to copy summary.", "error");
    });
}

function showToast(message, type = "success") {
    const toast = document.getElementById("toast");
    const toastMsg = document.getElementById("toast-message");
    const toastIcon = toast.querySelector(".toast-icon");

    toastMsg.innerText = message;

    // Adjust color scheme/icon based on type
    toast.className = "toast"; // Reset
    if (type === "success") {
        toast.style.borderColor = "var(--success-color)";
        toastIcon.className = "fa-solid fa-circle-check toast-icon";
        toastIcon.style.color = "var(--success-color)";
    } else if (type === "error") {
        toast.style.borderColor = "var(--error-color)";
        toastIcon.className = "fa-solid fa-circle-xmark toast-icon";
        toastIcon.style.color = "var(--error-color)";
    } else if (type === "warning") {
        toast.style.borderColor = "var(--warning-color)";
        toastIcon.className = "fa-solid fa-triangle-exclamation toast-icon";
        toastIcon.style.color = "var(--warning-color)";
    } else {
        toast.style.borderColor = "var(--primary-color)";
        toastIcon.className = "fa-solid fa-circle-info toast-icon";
        toastIcon.style.color = "var(--primary-color)";
    }

    toast.classList.remove("hidden");

    // Hide toast after 3 seconds
    setTimeout(() => {
        toast.classList.add("hidden");
    }, 4000);
}
