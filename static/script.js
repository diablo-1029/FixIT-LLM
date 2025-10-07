// Store ticket awaiting confirmation
let pendingTicket = null;

async function sendMessage() {
  const input = document.getElementById("user-input");
  const imageInput = document.getElementById("image-input");
  const chatBox = document.getElementById("chat-box");

  if (input.value.trim() === "" && !imageInput.files[0]) return;

  // Save message before clearing
  const messageText = input.value;

  // Clear text box immediately
  input.value = "";

  // Show user message bubble
  const userMsg = document.createElement("div");
  userMsg.classList.add("message", "user");

  if (imageInput.files[0]) {
    const imgPreview = document.createElement("img");
    imgPreview.src = URL.createObjectURL(imageInput.files[0]);
    imgPreview.classList.add("chat-image");
    userMsg.appendChild(imgPreview);

    if (messageText.trim() !== "") {
      const caption = document.createElement("div");
      caption.textContent = messageText;
      userMsg.appendChild(caption);
    }
  } else {
    userMsg.textContent = messageText;
  }

  chatBox.appendChild(userMsg);

  // ✅ If waiting for confirmation
  if (pendingTicket) {
    const answer = messageText.trim().toLowerCase();
    const botMsg = document.createElement("div");
    botMsg.classList.add("message", "bot");

    if (["yes", "y"].includes(answer)) {
      botMsg.innerHTML = `✅ Ticket submitted successfully!<br>
        <strong>Issue:</strong> ${pendingTicket.issue}<br>
        <strong>Location:</strong> ${pendingTicket.location || "N/A"}<br>
        <strong>Details:</strong> ${pendingTicket.details || "N/A"}`;
      pendingTicket = null; // clear after confirmation
    } else if (["no", "n"].includes(answer)) {
      botMsg.textContent = "❌ Ticket canceled. Please describe your issue again.";
      pendingTicket = null;
    } else {
      botMsg.textContent = "⚠️ Please answer with 'yes' or 'no'.";
    }

    chatBox.appendChild(botMsg);
    chatBox.scrollTop = chatBox.scrollHeight;
    return; // ⛔ stop here, don’t hit backend
  }

  // ✅ Otherwise → send to backend
  const formData = new FormData();
  formData.append("message", messageText);
  if (imageInput.files[0]) {
    formData.append("image", imageInput.files[0]);
  }

  try {
    const response = await fetch("/report", {
      method: "POST",
      body: formData
    });

    if (!response.ok) throw new Error("Server error");

    const data = await response.json();

    const botMsg = document.createElement("div");
    botMsg.classList.add("message", "bot");

    if (data.ai_reply) {
      botMsg.innerHTML = data.ai_reply.replace(/\n/g, "<br>");
    } else {
      botMsg.textContent = "⚠️ No response from FixIt Felix.";
    }

    chatBox.appendChild(botMsg);

    // If backend provides ticket → wait for confirmation
    if (data.ticket && data.ticket.issue) {
      pendingTicket = data.ticket;
    }

  } catch (error) {
    console.error("Fetch error:", error);
    const errorMsg = document.createElement("div");
    errorMsg.classList.add("message", "bot");
    errorMsg.textContent = "⚠️ Error: Could not reach FixIt Felix.";
    chatBox.appendChild(errorMsg);
  }

  // ✅ Now clear preview only AFTER backend finishes
  clearPreview();
  imageInput.value = "";
  chatBox.scrollTop = chatBox.scrollHeight;
}

// ✅ Clear the preview box
function clearPreview() {
  const previewImg = document.getElementById("preview-img");
  const previewBox = document.getElementById("image-preview");
  if (previewImg) previewImg.src = "";
  if (previewBox) previewBox.style.display = "none";
  document.getElementById("image-input").value = "";
}

// ✅ Show preview immediately when selecting image
document.getElementById("image-input").addEventListener("change", function () {
  const previewBox = document.getElementById("image-preview");
  const previewImg = document.getElementById("preview-img");

  if (this.files && this.files[0]) {
    previewImg.src = URL.createObjectURL(this.files[0]);
    previewBox.style.display = "block";
  } else {
    clearPreview();
  }
});

// ✅ Handle Enter to send, Shift+Enter for newline
document.getElementById("user-input").addEventListener("keydown", function (e) {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault(); // stop newline
    sendMessage();
  }
});
