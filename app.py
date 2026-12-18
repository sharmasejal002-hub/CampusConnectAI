import os
import re
from difflib import SequenceMatcher
from functools import wraps

from dotenv import load_dotenv
from flask import Flask, render_template, request, jsonify, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
from db import query_db, execute_db

load_dotenv()
app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "development-secret-change-me")
STOP_WORDS = {"the","is","are","a","an","to","of","for","in","on","and","i","you","what","how","can","do","about"}

def clean_text(value):
    return re.sub(r"[^a-z0-9 ]", " ", (value or "").lower()).strip()

def find_answer(question):
    normalized = clean_text(question)
    if not normalized:
        return None
    rows = query_db("SELECT id, category, question, answer FROM knowledge_base")
    q_words = set(normalized.split()) - STOP_WORDS
    best, best_score = None, 0.0
    for row in rows:
        candidate = clean_text(row["question"])
        c_words = set(candidate.split()) - STOP_WORDS
        overlap = len(q_words & c_words) / max(1, len(q_words | c_words))
        score = max(SequenceMatcher(None, normalized, candidate).ratio(), overlap * 1.35)
        if score > best_score:
            best, best_score = row, score
    return best if best_score >= 0.28 else None

def is_greeting(question):
    return clean_text(question) in {"hi", "hello", "hey", "good morning", "good afternoon", "good evening"}

def admin_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not session.get("is_admin"):
            if request.path.startswith("/admin/api/"):
                return jsonify({"error": "Admin login required"}), 401
            return redirect(url_for("admin_login"))
        return fn(*args, **kwargs)
    return wrapped

def record_chat(question, answer, conversation_key=None):
    execute_db("INSERT INTO chat_logs (user_question) VALUES (%s)", (question,))
    if not conversation_key:
        return
    conv = query_db("SELECT id FROM conversations WHERE conversation_key=%s", (conversation_key,), fetch="one")
    if conv:
        conversation_id = conv["id"]
    else:
        conversation_id = execute_db(
            "INSERT INTO conversations (conversation_key,user_id,title) VALUES (%s,%s,%s)",
            (conversation_key, session.get("user_id"), question[:70] or "New Chat")
        )
    execute_db("INSERT INTO messages (conversation_id,role,content) VALUES (%s,'user',%s)", (conversation_id, question))
    execute_db("INSERT INTO messages (conversation_id,role,content) VALUES (%s,'assistant',%s)", (conversation_id, answer))

@app.route("/")
def index():
    notices = query_db("SELECT title,body,category,created_at FROM notices WHERE published=1 ORDER BY created_at DESC LIMIT 6")
    return render_template("index.html", notices=notices, user=session.get("full_name"))

@app.route("/chat", methods=["POST"])
def chat():
    data = request.get_json(silent=True) or request.form
    question = (data.get("message") or data.get("question") or "").strip()
    key = (data.get("conversation_key") or "").strip()[:100] or None
    if not question:
        return jsonify({"reply": "Please enter a question."}), 400
    if is_greeting(question):
        answer = "Hello! I'm CampusConnect AI. Ask me about admissions, courses, fees, examinations, placements, or college facilities."
    else:
        match = find_answer(question)
        if match:
            answer = match["answer"]
        else:
            answer = "I couldn't find an answer in the college information available to me. Your question has been recorded for the admin team."
            execute_db("INSERT INTO unanswered_questions (question) VALUES (%s)", (question,))
    record_chat(question, answer, key)
    return jsonify({"reply": answer})

@app.route("/feedback", methods=["POST"])
def feedback():
    data = request.get_json(silent=True) or request.form
    try:
        rating = int(data.get("rating", 0))
    except (TypeError, ValueError):
        rating = 0
    comment = (data.get("comment") or "").strip()[:2000]
    if rating not in range(1, 6):
        return jsonify({"error": "Choose a rating from 1 to 5."}), 400
    execute_db("INSERT INTO feedback (rating,comment) VALUES (%s,%s)", (rating, comment or None))
    return jsonify({"ok": True, "message": "Thank you for your feedback!"})

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not name or not email or len(password) < 8:
            flash("Enter your name, email and a password of at least 8 characters.")
        elif query_db("SELECT id FROM users WHERE email=%s", (email,), fetch="one"):
            flash("An account with this email already exists.")
        else:
            uid = execute_db("INSERT INTO users (full_name,email,password_hash) VALUES (%s,%s,%s)",
                             (name, email, generate_password_hash(password)))
            session.update(user_id=uid, full_name=name)
            return redirect(url_for("index"))
    return render_template("auth.html", mode="register", user=session.get("full_name"))

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        user = query_db("SELECT * FROM users WHERE email=%s", (email,), fetch="one")
        if user and check_password_hash(user["password_hash"], request.form.get("password", "")):
            session.update(user_id=user["id"], full_name=user["full_name"])
            return redirect(url_for("index"))
        flash("Invalid email or password.")
    return render_template("auth.html", mode="login", user=session.get("full_name"))

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        stored_hash = os.getenv("ADMIN_PASSWORD_HASH", "")
        if email == os.getenv("ADMIN_EMAIL", "") and stored_hash and check_password_hash(stored_hash, password):
            session["is_admin"] = True
            return redirect(url_for("admin_dashboard"))
        flash("Invalid admin credentials. Check your .env settings.")
    return render_template("admin_login.html", user=session.get("full_name"))

@app.route("/admin/logout")
def admin_logout():
    session.pop("is_admin", None)
    return redirect(url_for("admin_login"))

@app.route("/admin")
@admin_required
def admin_dashboard():
    stats = {
        "faqs": query_db("SELECT COUNT(*) AS n FROM knowledge_base", fetch="one")["n"],
        "chats": query_db("SELECT COUNT(*) AS n FROM chat_logs", fetch="one")["n"],
        "feedback": query_db("SELECT COUNT(*) AS n FROM feedback", fetch="one")["n"],
        "unanswered": query_db("SELECT COUNT(*) AS n FROM unanswered_questions WHERE status='open'", fetch="one")["n"],
    }
    return render_template("admin_dashboard.html", stats=stats, user=None)

@app.route("/admin/api/faqs", methods=["GET", "POST"])
@admin_required
def admin_faqs():
    if request.method == "GET":
        return jsonify(query_db("SELECT id,category,question,answer FROM knowledge_base ORDER BY category,question"))
    data = request.get_json(silent=True) or {}
    values = [(data.get(k) or "").strip() for k in ("category", "question", "answer")]
    if not all(values):
        return jsonify({"error": "Category, question and answer are required."}), 400
    new_id = execute_db("INSERT INTO knowledge_base (category,question,answer) VALUES (%s,%s,%s)", tuple(values))
    return jsonify({"ok": True, "id": new_id}), 201

@app.route("/admin/api/faqs/<int:faq_id>", methods=["PUT", "DELETE"])
@admin_required
def admin_faq(faq_id):
    if request.method == "DELETE":
        execute_db("DELETE FROM knowledge_base WHERE id=%s", (faq_id,))
        return jsonify({"ok": True})
    data = request.get_json(silent=True) or {}
    values = [(data.get(k) or "").strip() for k in ("category", "question", "answer")]
    if not all(values):
        return jsonify({"error": "All FAQ fields are required."}), 400
    execute_db("UPDATE knowledge_base SET category=%s,question=%s,answer=%s WHERE id=%s", (*values, faq_id))
    return jsonify({"ok": True})

@app.route("/admin/api/unanswered")
@admin_required
def unanswered():
    return jsonify(query_db("SELECT id,question,status,created_at FROM unanswered_questions ORDER BY created_at DESC"))

@app.route("/admin/api/unanswered/<int:item_id>", methods=["PUT"])
@admin_required
def update_unanswered(item_id):
    status = (request.get_json(silent=True) or {}).get("status")
    if status not in {"open", "resolved", "dismissed"}:
        return jsonify({"error": "Invalid status."}), 400
    execute_db("UPDATE unanswered_questions SET status=%s,resolved_at=IF(%s='resolved',CURRENT_TIMESTAMP,NULL) WHERE id=%s",
               (status, status, item_id))
    return jsonify({"ok": True})

@app.route("/admin/api/notices", methods=["GET", "POST"])
@admin_required
def notices_api():
    if request.method == "GET":
        return jsonify(query_db("SELECT id,title,body,category,published,created_at FROM notices ORDER BY created_at DESC"))
    data = request.get_json(silent=True) or {}
    title = (data.get("title") or "").strip()
    body = (data.get("body") or "").strip()
    category = (data.get("category") or "General").strip()
    if not title or not body:
        return jsonify({"error": "Title and body are required."}), 400
    nid = execute_db("INSERT INTO notices (title,body,category) VALUES (%s,%s,%s)", (title, body, category))
    return jsonify({"ok": True, "id": nid}), 201

@app.errorhandler(500)
def server_error(error):
    app.logger.exception(error)
    return render_template("error.html", user=session.get("full_name")), 500

if __name__ == "__main__":
    app.run(debug=os.getenv("FLASK_DEBUG", "false").lower() == "true")
