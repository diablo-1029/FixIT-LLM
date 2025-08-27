from flask import Flask, request, jsonify, render_template, session
import ollama
import os
import json
import logging

app = Flask(__name__)
app.secret_key = "supersecretkey"  # needed for session storage
app.config["UPLOAD_FOLDER"] = "uploads"

# Ensure uploads folder exists
os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

# Set up logging
logging.basicConfig(level=logging.DEBUG)


@app.route("/")
def home():
    return render_template("chat.html")


@app.route("/report", methods=["POST"])
def report_issue():
    user_message = request.form.get("message", "")
    image_file = request.files.get("image")

    # Save image if uploaded
    image_path = None
    if image_file:
        image_path = os.path.join(app.config["UPLOAD_FOLDER"], image_file.filename)
        image_file.save(image_path)

    # Restore conversation
    conversation = session.get("conversation", {})
    if "ticket" not in conversation:
        conversation["ticket"] = {
            "building": None,
            "room": None,
            "item": None,
            "intent": None,
        }
    ticket = conversation["ticket"]

    # Prompt for extraction
    prompt = f"""
    You are FixIt Felix 🤖, a classroom issue reporting assistant.
    Extract structured data from the student's message.

    Message: "{user_message}"
    Image: {"Attached" if image_path else "None"}

    Respond ONLY in JSON format like this:
    {{
      "building": "MBA/PTC/CMA/RS/BE/NH/Library or null",
      "room": "Room 101 / 2nd Floor / etc. or null",
      "item": "chair/table/projector/etc. or null",
      "intent": "broken/missing/problem or null"
    }}

    If the message is just small talk (hi, hello, etc.), reply with:
    {{ "chat": "friendly reply here" }}
    """

    # Send to Ollama model (LLaVA if image, LLaMA if text-only)
    if image_path:
        response = ollama.chat(
            model="llava",
            messages=[{"role": "user", "content": prompt}],
            images=[image_path],
        )
    else:
        response = ollama.chat(
            model="llama3",
            messages=[{"role": "user", "content": prompt}],
        )

    ai_reply = response["message"]["content"]
    logging.debug(f"Raw AI reply: {ai_reply}")

    # Default safe reply
    bot_reply = "⚠️ Sorry, I couldn’t process that. Please rephrase."

    try:
        parsed = json.loads(ai_reply)

        # If casual chat
        if "chat" in parsed:
            bot_reply = parsed["chat"]
        else:
            # Update ticket with AI extracted fields
            for key in ["building", "room", "item", "intent"]:
                if parsed.get(key):
                    ticket[key] = parsed[key]

            # Find missing fields
            missing = [k for k, v in ticket.items() if not v]
            if missing:
                bot_reply = f"I still need the following details: {', '.join(missing)}."
            else:
                bot_reply = (
                    f"✅ Ticket Preview:<br>"
                    f"📍 Building: {ticket['building']}<br>"
                    f"🏫 Room: {ticket['room']}<br>"
                    f"📦 Item: {ticket['item']}<br>"
                    f"⚠️ Intent: {ticket['intent']}<br><br>"
                    f"Do you want me to submit this ticket?"
                )

    except Exception as e:
        logging.error(f"JSON parse failed: {e}")
        logging.error(f"Ollama reply content: {ai_reply}")

    # Save conversation
    conversation["ticket"] = ticket
    session["conversation"] = conversation

    return jsonify({"ai_reply": bot_reply, "ticket": ticket})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
