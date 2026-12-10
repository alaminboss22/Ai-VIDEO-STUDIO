const API_BASE = window.AI_VIDEO_STUDIO_API || "http://127.0.0.1:8000";

const promptInput = document.getElementById("promptInput");
const composerForm = document.getElementById("composerForm");
const messageList = document.getElementById("messageList");
const fileInput = document.getElementById("fileInput");
const toast = document.getElementById("toast");

function showToast(message) {
  toast.textContent = message;
  toast.classList.add("show");
  window.clearTimeout(showToast.timer);
  showToast.timer = window.setTimeout(() => toast.classList.remove("show"), 2400);
}

function addMessage(text, className) {
  const message = document.createElement("div");
  message.className = className;
  message.textContent = text;
  messageList.appendChild(message);
  message.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

function resizeComposer() {
  promptInput.style.height = "auto";
  promptInput.style.height = Math.min(promptInput.scrollHeight, 180) + "px";
}

promptInput.addEventListener("input", resizeComposer);
promptInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    composerForm.requestSubmit();
  }
});

composerForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const value = promptInput.value.trim();
  if (!value) return;
  addMessage(value, "user-message");
  promptInput.value = "";
  resizeComposer();
  showToast("Chat API is the next integration step. Your message is shown locally.");
});

document.querySelectorAll(".quick-card").forEach((card) => {
  card.addEventListener("click", () => {
    promptInput.value = card.dataset.prompt || "";
    resizeComposer();
    promptInput.focus();
  });
});

document.getElementById("attachButton").addEventListener("click", () => fileInput.click());
fileInput.addEventListener("change", () => {
  const names = Array.from(fileInput.files || []).map((file) => file.name);
  if (names.length) showToast("Selected: " + names.join(", "));
});

document.getElementById("modelButton").addEventListener("click", () => {
  const label = document.getElementById("modelLabel");
  label.textContent = label.textContent === "Auto model" ? "Manual (not connected)" : "Auto model";
  showToast("Model routing will be enabled in the provider integration stage.");
});

document.getElementById("reasoningButton").addEventListener("click", () => {
  const label = document.getElementById("reasoningLabel");
  const levels = ["Low", "Medium", "High"];
  label.textContent = levels[(levels.indexOf(label.textContent) + 1) % levels.length];
});

document.getElementById("newProject").addEventListener("click", () => {
  showToast("Project creation API is scheduled for the next backend stage.");
});

document.getElementById("menuToggle").addEventListener("click", () => {
  document.getElementById("sidebar").classList.toggle("open");
});

async function checkApi() {
  const status = document.getElementById("apiStatus");
  try {
    const response = await fetch(API_BASE + "/api/health", { headers: { Accept: "application/json" } });
    if (!response.ok) throw new Error("API returned " + response.status);
    const data = await response.json();
    status.textContent = data.status === "ok" ? "Connected" : "Unavailable";
    status.previousElementSibling.style.background = data.status === "ok" ? "#54c58a" : "#d6a54c";
  } catch {
    status.textContent = "Offline";
    status.previousElementSibling.style.background = "#d66b6b";
  }
}

checkApi();
