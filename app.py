from flask import Flask, request, jsonify, render_template, session
import ollama
import os
import json
import logging
import re
from PIL import Image
import io

# Flask app
application = Flask(__name__)
application.secret_key = "supersecretkey"  # needed for session storage
application.config["UPLOAD_FOLDER"] = "uploads"

# Ensure uploads folder exists
os.makedirs(application.config["UPLOAD_FOLDER"], exist_ok=True)

# Set up logging
logging.basicConfig(level=logging.DEBUG)


# ---- JSON Cleanup Helper ----
def clean_json(ai_reply: str) -> str:
    match = re.search(r"\{.*\}", ai_reply, re.DOTALL)
    if match:
        ai_reply = match.group(0)

    ai_reply = re.sub(r"[^\{\}\[\]\":,a-zA-Z0-9_\s\-]", "", ai_reply)
    ai_reply = re.sub(r'(\s*)([A-Za-z0-9_]+)(\s*):', r'\1"\2"\3:', ai_reply)

    replacements = {
        "Hendry": "building",
        "hendry": "building",
        "Building": "building",
        "Room": "room",
        "Item": "item",
        "Intent": "intent",
        "Notes": "notes",
    }
    for wrong, correct in replacements.items():
        ai_reply = ai_reply.replace(wrong, correct)

    return ai_reply


# ---- Standardize field values ----
def normalize_fields(ticket: dict) -> dict:
    if ticket.get("item"):
        item = ticket["item"].lower()
        if "chair" in item:
            ticket["item"] = "chair"
        elif "desk" in item or "table" in item:
            ticket["item"] = "desk"
        elif "projector" in item:
            ticket["item"] = "projector"

    if ticket.get("intent"):
        intent = ticket["intent"].lower()
        if "broken" in intent:
            ticket["intent"] = "broken"
        elif "missing" in intent:
            ticket["intent"] = "missing"
        elif "problem" in intent or "issue" in intent:
            ticket["intent"] = "problem"

    return ticket


# ---- Resize/Compress Image ----
def resize_image(image_path, max_size=(512, 512)) -> bytes:
    """Resize and compress image to avoid crashing Ollama LLaVA."""
    with Image.open(image_path) as img:
        img = img.convert("RGB")
        img.thumbnail(max_size)  # keeps aspect ratio
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=80)
        return buf.getvalue()


@application.route("/")
def home():
    return render_template("chat.html")


@application.route("/report", methods=["POST"])
def report_issue():
    user_message = request.form.get("message", "")
    image_file = request.files.get("image")

    image_path = None
    if image_file and image_file.filename:
        image_path = os.path.join(application.config["UPLOAD_FOLDER"], image_file.filename)
        image_file.save(image_path)

    conversation = session.get("conversation", {})
    if "ticket" not in conversation:
        conversation["ticket"] = {
            "building": None,
            "room": None,
            "item": None,
            "intent": None,
            "notes": None
        }
    if "previewed" not in conversation:
        conversation["previewed"] = False
    ticket = conversation["ticket"]

    # --- Handle preview confirmation ---
    if conversation.get("previewed", False):
        if user_message.lower() in ["yes", "y"]:
            bot_reply = "✅ Ticket submitted successfully! Thank you for reporting."
            conversation["ticket"] = {
                "building": None,
                "room": None,
                "item": None,
                "intent": None,
                "notes": None
            }
            conversation["previewed"] = False
            session["conversation"] = conversation
            return jsonify({"ai_reply": bot_reply, "ticket": {}})
        elif user_message.lower() in ["no", "n"]:
            bot_reply = "❌ Ticket discarded. You can start a new report anytime."
            conversation["ticket"] = {
                "building": None,
                "room": None,
                "item": None,
                "intent": None,
                "notes": None
            }
            conversation["previewed"] = False
            session["conversation"] = conversation
            return jsonify({"ai_reply": bot_reply, "ticket": {}})
        else:
            return jsonify({"ai_reply": "Please reply with 'yes' or 'no'.", "ticket": ticket})

    # --- If image uploaded, extract item & intent ---
    if image_path and not ticket["item"] and not ticket["intent"]:
        prompt_img = """
        You are FixIt Felix 🤖, an assistant for reporting classroom issues.
        Look at the image and extract ONLY:
        {
          "item": "chair/table/projector/etc. or null",
          "intent": "broken/missing/problem or null",
          "notes": "short human-friendly description of what looks wrong in the photo (e.g., 'chair with broken leg', 'projector not turning on')"
        }
        """
        try:
            # ✅ Resize/compress before sending to Ollama
            image_bytes = resize_image(image_path)

            response = ollama.chat(
                model="llava:7b",
                messages=[{
                    "role": "user",
                    "content": prompt_img,
                    "images": [image_bytes]
                }]
            )

            ai_reply = response["message"]["content"].strip()
            logging.debug(f"Image AI reply: {ai_reply}")

            try:
                parsed = json.loads(ai_reply)
            except Exception:
                cleaned = clean_json(ai_reply)
                parsed = json.loads(cleaned)

            if "item" in parsed:
                ticket["item"] = parsed["item"]
            if "intent" in parsed:
                ticket["intent"] = parsed["intent"]
            if "notes" in parsed:
                ticket["notes"] = parsed["notes"]

            ticket = normalize_fields(ticket)

            conversation["ticket"] = ticket
            session["conversation"] = conversation

            bot_reply = f"I see, a {ticket['intent']} {ticket['item']}. Can you give me the building and room number?"
            return jsonify({"ai_reply": bot_reply, "ticket": ticket})

        except Exception as e:
            logging.error(f"Error processing image: {e}")
            return jsonify({"ai_reply": "⚠️ Could not analyze the image. Please describe the issue.", "ticket": ticket})

    # --- Handle text input normally ---
    prompt = f"""
    You are FixIt Felix 🤖, a classroom issue reporting assistant.
    Your job:
    - Extract structured data (building, room, item, intent) from the student's input
    - If the user is doing small talk (hi, hello, thanks, etc.), reply with:
      {{ "chat": "friendly reply here" }}
    - If unrelated, reply with:
      {{ "unrelated": "⚠️ Sorry, I’m only built to help with classroom issue reporting and small talk." }}

    Message: "{user_message}"

    Respond ONLY in JSON format like this:
    {{
      "building": "MBA/PTC/CMA/RS/BE/NH/Library or null",
      "room": "Room 101 / 2nd Floor / etc. or null",
      "item": "chair/table/projector/etc. or null",
      "intent": "broken/missing/problem or null",
      "notes": "optional short description or null"
    }}
    """

    try:
        response = ollama.chat(model="symonvalencia/fixitV2", messages=[{"role": "user", "content": prompt}])
        ai_reply = response["message"]["content"].strip()
        logging.debug(f"Text AI reply: {ai_reply}")

        bot_reply = "⚠️ Sorry, I couldn’t process that. Please rephrase."

        try:
            parsed = json.loads(ai_reply)
        except Exception:
            cleaned = clean_json(ai_reply)
            parsed = json.loads(cleaned)

        if "chat" in parsed:
            bot_reply = parsed["chat"]

        elif "unrelated" in parsed:
            bot_reply = parsed["unrelated"]

        else:
            for key in ["building", "room", "item", "intent", "notes"]:
                if parsed.get(key):
                    ticket[key] = parsed[key]

            ticket = normalize_fields(ticket)

            missing = [k for k, v in ticket.items() if not v]

            if ticket["item"] and ticket["intent"] and ("building" in missing or "room" in missing):
                bot_reply = f"I see, a {ticket['intent']} {ticket['item']}. Can you give me the building and room number?"
            elif missing:
                bot_reply = f"I still need the following details: {', '.join(missing)}."
            else:
                bot_reply = (
                    f"✅ Ticket Preview:<br>"
                    f"📍 Building: {ticket['building']}<br>"
                    f"🏫 Room: {ticket['room']}<br>"
                    f"📦 Item: {ticket['item']}<br>"
                    f"⚠️ Intent: {ticket['intent']}<br>"
                    f"📝 Notes: {ticket['notes']}<br><br>"
                    f"Do you want me to submit this ticket? (yes/no)"
                )
                conversation["previewed"] = True

    except Exception as e:
        logging.error(f"Error parsing AI reply: {e}")
        bot_reply = "⚠️ Something went wrong, please try again."

    conversation["ticket"] = ticket
    session["conversation"] = conversation

    return jsonify({"ai_reply": bot_reply, "ticket": ticket})


if __name__ == "__main__":
    application.run(host="0.0.0.0", port=5000, debug=True)
