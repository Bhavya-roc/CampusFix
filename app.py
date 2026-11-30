
import os
from datetime import datetime
from dotenv import load_dotenv

from flask import (
    Flask, render_template, request,
    redirect, url_for, flash, session, jsonify
)

from werkzeug.utils import secure_filename

from database import connect_db
from priority import rank_complaints

load_dotenv()
app = Flask(__name__)
@app.errorhandler(413)
def file_too_large(error):
    flash("Your total upload exceeds the 100 MB limit.")
    return redirect(url_for("submit_complaint"))

app.secret_key = os.getenv("FLASK_SECRET_KEY")

# Maximum combined upload size: 100MB
app.config["MAX_CONTENT_LENGTH"] = 100 * 1024 * 1024

UPLOAD_FOLDER = os.path.join("static", "uploads")

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

os.makedirs(UPLOAD_FOLDER, exist_ok=True)



ALLOWED_EXTENSIONS = ["png", "jpg", "jpeg", "gif"]

ALLOWED_VIDEO_EXTENSIONS = ["mp4", "mov", "webm"]

# Check whether a student is logged in

def student_logged_in():

    return session.get("role") == "student"


# Check whether an administrator is logged in

def admin_logged_in():

    return session.get("role") == "admin"

# Student class

class Student:

    def __init__(self, student_id, student_name):

        self.student_id = student_id.strip()
        self.student_name = student_name.strip()


# Check image extension

def allowed_file(filename):

    if "." not in filename:
        return False

    extension = filename.rsplit(".", 1)[1].lower()

    return extension in ALLOWED_EXTENSIONS
# Check video extension

def allowed_video(filename):

    if "." not in filename:
        return False

    extension = filename.rsplit(".", 1)[1].lower()

    return extension in ALLOWED_VIDEO_EXTENSIONS

# Homepage

# Public landing page

@app.route("/")
def home():

    return render_template("landing.html")


# Existing student dashboard

@app.route("/student/dashboard")
def student_dashboard():

    if not student_logged_in():
        return redirect(url_for("login"))

    return render_template("index.html")

# Submit complaint



# Submit complaint

@app.route("/submit", methods=["GET", "POST"])
def submit_complaint():
    if not student_logged_in(): return redirect(url_for("login"))

    if request.method == "POST":

        student = Student(
            session["account_id"],
            session["full_name"]
        )

        category = request.form["category"]
        location = request.form["location"].strip()
        description = request.form["description"].strip()
        severity = int(request.form["severity"])

        if severity < 1 or severity > 5:
            flash("Invalid severity selected.")
            return redirect(url_for("submit_complaint"))

        # Get uploaded files

        image = request.files.get("photo")
        video = request.files.get("video")

        # Validate image

        if image and image.filename:

            if not allowed_file(image.filename):
                flash("Invalid image format.")
                return redirect(url_for("submit_complaint"))

            image.seek(0, 2)
            image_size = image.tell()
            image.seek(0)

            if image_size > 10 * 1024 * 1024:
                flash("Photograph must be smaller than 10 MB.")
                return redirect(url_for("submit_complaint"))

        # Validate video

        if video and video.filename:

            if not allowed_video(video.filename):
                flash("Invalid video format.")
                return redirect(url_for("submit_complaint"))

            video.seek(0, 2)
            video_size = video.tell()
            video.seek(0)

            if video_size > 100 * 1024 * 1024:
                flash("Video must be smaller than 100 MB.")
                return redirect(url_for("submit_complaint"))

        # Connect to database

        db = connect_db()

        if db is None:
            flash("Database connection failed.")
            return redirect(url_for("submit_complaint"))

        cursor = db.cursor(dictionary=True)

        saved_files = []

        try:

            # Find an existing unresolved complaint

            cursor.execute(
                """
                SELECT complaint_id
                FROM complaints
                WHERE LOWER(category) = LOWER(%s)
                AND LOWER(location) = LOWER(%s)
                AND status != 'Resolved'
                LIMIT 1
                """,
                (category, location)
            )

            existing = cursor.fetchone()

            if existing:

                complaint_id = existing["complaint_id"]

                # Link this student to the existing complaint

                cursor.execute(
                    """
                    INSERT INTO complaint_reports
                    (complaint_id, student_id)
                    VALUES (%s, %s)
                    """,
                    (complaint_id, student.student_id)
                )

            else:

                # Create a new complaint

                cursor.execute(
                    """
                    INSERT INTO complaints
                    (
                        student_name,
                        student_id,
                        category,
                        location,
                        description,
                        severity,
                        affected_people,
                        status
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, 1, 'Pending')
                    """,
                    (
                        student.student_name,
                        student.student_id,
                        category,
                        location,
                        description,
                        severity
                    )
                )

                complaint_id = cursor.lastrowid

                # Add the first reporting student

                cursor.execute(
                    """
                    INSERT INTO complaint_reports
                    (complaint_id, student_id)
                    VALUES (%s, %s)
                    """,
                    (complaint_id, student.student_id)
                )

            # Save photograph evidence

            if image and image.filename:

                filename = secure_filename(image.filename)

                unique_name = (
                    str(datetime.now().timestamp()).replace(".", "")
                    + "_" + filename
                )

                image_path = os.path.join(
                    app.config["UPLOAD_FOLDER"],
                    unique_name
                )

                image.save(image_path)

                saved_files.append(image_path)

                cursor.execute(
                    """
                    INSERT INTO complaint_evidence
                    (complaint_id, file_path, file_type)
                    VALUES (%s, %s, 'image')
                    """,
                    (complaint_id, "uploads/" + unique_name)
                )

            # Save video evidence

            if video and video.filename:

                filename = secure_filename(video.filename)

                unique_name = (
                    str(datetime.now().timestamp()).replace(".", "")
                    + "_" + filename
                )

                video_path = os.path.join(
                    app.config["UPLOAD_FOLDER"],
                    unique_name
                )

                video.save(video_path)

                saved_files.append(video_path)

                cursor.execute(
                    """
                    INSERT INTO complaint_evidence
                    (complaint_id, file_path, file_type)
                    VALUES (%s, %s, 'video')
                    """,
                    (complaint_id, "uploads/" + unique_name)
                )

            db.commit()

        except Exception as error:

            db.rollback()

            # Remove files if the database operation failed

            for file_path in saved_files:

                if os.path.exists(file_path):
                    os.remove(file_path)

            print("Complaint submission error:", error)

            flash(
                "Could not submit complaint. "
                "You may have already reported this incident."
            )

            return redirect(url_for("submit_complaint"))

        finally:

            cursor.close()
            db.close()

        return render_template(
            "thank_you.html",
            student_name=student.student_name,
            student_id=student.student_id,
            complaint_id=complaint_id
        )

    return render_template("submit.html")






# View complaints belonging to the logged-in student

@app.route("/my-complaints")
def my_complaints():

    if not student_logged_in():
        return redirect(url_for("login"))

    student_id = session["account_id"]

    db = connect_db()

    if db is None:
        flash("Database connection failed.")
        return redirect(url_for("home"))

    cursor = db.cursor(dictionary=True)

    try:

        cursor.execute(
            """
            SELECT DISTINCT
                c.complaint_id,
                c.category,
                c.location,
                c.description,
                c.severity,
                c.status,
                c.created_at,
                c.image_path

            FROM complaints c

            JOIN complaint_reports r
                ON c.complaint_id = r.complaint_id

            WHERE r.student_id = %s

            ORDER BY c.created_at DESC
            """,
            (student_id,)
        )

        complaints = cursor.fetchall()

        return render_template(
            "my_complaints.html",
            complaints=complaints,
            searched=True,
            student_id=student_id
        )

    except Exception as error:

        print("My complaints error:", error)
        flash("Could not load your complaints.")
        return redirect(url_for("home"))

    finally:
        cursor.close()
        db.close()


# Administrator login


# Student registration

@app.route("/register", methods=["GET", "POST"])
def register():

    if session.get("role"):
        return redirect(url_for("home"))


    if request.method == "POST":

        student_id = request.form["account_id"].strip()
        student_name = request.form["full_name"].strip()
        password = request.form["password"]

        if not student_id or not student_name or not password:
            flash("Please complete all fields.")
            return redirect(url_for("register"))

        db = connect_db()

        if db is None:
            flash("Database connection failed.")
            return redirect(url_for("register"))

        cursor = db.cursor()

        try:

            cursor.execute(
                """
                INSERT INTO users
                (account_id, full_name, password, role)
                VALUES (%s, %s, %s, 'student')
                """,
                (student_id, student_name, password)
            )

            db.commit()

            flash("Account created! You can now log in.")
            return redirect(url_for("login"))

        except Exception as error:

            db.rollback()
            print("Registration error:", error)

            flash("This Student ID is already registered.")

        finally:
            cursor.close()
            db.close()

    return render_template("register.html")


# Shared student and administrator login

@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("role"):
        return redirect(url_for("home"))

    if request.method == "POST":

        account_id = request.form["account_id"].strip()
        password = request.form["password"]
        admin_mode = request.form.get("admin_mode") == "on"

        db = connect_db()

        if db is None:
            flash("Database connection failed.")
            return redirect(url_for("login"))

        cursor = db.cursor(dictionary=True)

        cursor.execute(
            """
            SELECT *
            FROM users
            WHERE account_id = %s
            AND password = %s
            """,
            (account_id, password)
        )

        user = cursor.fetchone()

        cursor.close()
        db.close()

        if user is None:
            flash("Incorrect ID or password.")
            return redirect(url_for("login"))

        # Check the requested account type

        if admin_mode and user["role"] != "admin":
            flash("This account does not have administrator access.")
            return redirect(url_for("login"))

        if not admin_mode and user["role"] != "student":
            flash("Please select administrator login.")
            return redirect(url_for("login"))

        # Create login session

        session.clear()

        session["user_id"] = user["user_id"]
        session["account_id"] = user["account_id"]
        session["full_name"] = user["full_name"]
        session["role"] = user["role"]

        if user["role"] == "admin":
            return redirect(url_for("admin_dashboard"))

        return redirect(url_for("student_dashboard"))

    return render_template("login.html")


# Logout

@app.route("/logout")
def logout():

    session.clear()

    flash("You have been logged out.")

    return redirect(url_for("home"))


# Administrator dashboard

@app.route("/admin/dashboard")
def admin_dashboard():

    if not admin_logged_in():
        return redirect(url_for("login"))

    db = connect_db()

    if db is None:
        flash("Database connection failed.")
        return redirect(url_for("home"))

    cursor = db.cursor(dictionary=True)

    try:

        cursor.execute("""
            SELECT
                c.*,
                COUNT(DISTINCT r.student_id) AS affected_people,
                DATEDIFF(NOW(), c.created_at) AS waiting_days
            FROM complaints c
            LEFT JOIN complaint_reports r
                ON c.complaint_id = r.complaint_id
            GROUP BY c.complaint_id
        """)

        rows = cursor.fetchall()

        # Retrieve all evidence attached to each complaint
        for row in rows:

            cursor.execute("""
                SELECT evidence_id, file_path, file_type
                FROM complaint_evidence
                WHERE complaint_id = %s
                ORDER BY evidence_id ASC
            """, (row["complaint_id"],))

            row["evidence"] = cursor.fetchall()

        # Calculate and sort complaint priorities
        complaints = rank_complaints(rows)

        total_complaints = len(complaints)
        pending_count = sum(
            1 for c in complaints if c["status"] == "Pending"
        )
        progress_count = sum(
            1 for c in complaints if c["status"] == "In Progress"
        )
        resolved_count = sum(
            1 for c in complaints if c["status"] == "Resolved"
        )

        return render_template(
            "admin.html",
            complaints=complaints,
            stats={
                "total": total_complaints,
                "pending": pending_count,
                "progress": progress_count,
                "resolved": resolved_count
            }
        )

    except Exception as error:

        print("Admin dashboard error:", error)
        flash("Could not load the administrator dashboard.")
        return redirect(url_for("home"))

    finally:
        cursor.close()
        db.close()


# Update complaint status

@app.route(
    "/admin/update/<int:complaint_id>",
    methods=["POST"]
)
def update_status(complaint_id):
    if not admin_logged_in():
        return redirect(url_for("login"))

    new_status = request.form["status"]

    if new_status not in [
        "Pending",
        "In Progress",
        "Resolved"
    ]:

        flash("Invalid status.")
        return redirect(url_for("admin_dashboard"))

    db = connect_db()

    if db:

        cursor = db.cursor()

        cursor.execute(
            """
            UPDATE complaints
            SET status = %s
            WHERE complaint_id = %s
            """,
            (new_status, complaint_id)
        )

        db.commit()

        cursor.close()
        db.close()

        flash("Complaint status updated.")

    return redirect(url_for("admin_dashboard"))

# delete route



# Delete evidence from a resolved complaint

@app.route("/admin/clear-evidence/<int:complaint_id>", methods=["POST"])
def clear_evidence(complaint_id):
    if not admin_logged_in():
        return redirect(url_for("login"))

    db = connect_db()

    if db is None:
        flash("Database connection failed.")
        return redirect(url_for("admin_dashboard"))

    cursor = db.cursor(dictionary=True)

    try:

        # Check that the complaint exists and is resolved

        cursor.execute(
            """
            SELECT status
            FROM complaints
            WHERE complaint_id = %s
            """,
            (complaint_id,)
        )

        complaint = cursor.fetchone()

        if complaint is None:

            flash("Complaint not found.")

        elif complaint["status"] != "Resolved":

            flash("Evidence can only be cleared from resolved complaints.")

        else:

            # Retrieve all attached evidence

            cursor.execute(
                """
                SELECT file_path
                FROM complaint_evidence
                WHERE complaint_id = %s
                """,
                (complaint_id,)
            )

            evidence = cursor.fetchall()

            # Delete evidence records from MySQL

            cursor.execute(
                """
                DELETE FROM complaint_evidence
                WHERE complaint_id = %s
                """,
                (complaint_id,)
            )

            db.commit()

            # Delete the actual uploaded files

            deleted_count = 0

            for item in evidence:

                filename = os.path.basename(item["file_path"])

                full_path = os.path.join(
                    app.config["UPLOAD_FOLDER"],
                    filename
                )

                if os.path.exists(full_path):

                    os.remove(full_path)
                    deleted_count += 1

            flash(
                str(deleted_count)
                + " evidence file(s) cleared from complaint #"
                + str(complaint_id)
                + ". The complaint history has been preserved."
            )

    except Exception as error:

        db.rollback()

        print("Evidence deletion error:", error)

        flash("Could not clear complaint evidence.")

    finally:

        cursor.close()
        db.close()

    return redirect(url_for("admin_dashboard"))



# Delete a complaint (Administrator only)


# Delete a complaint and all its associated evidence

@app.route("/admin/delete/<int:complaint_id>", methods=["POST"])
def delete_complaint(complaint_id):

    if not admin_logged_in():
        return redirect(url_for("login"))

    db = connect_db()

    if db is None:
        flash("Database connection failed.")
        return redirect(url_for("admin_dashboard"))

    cursor = db.cursor(dictionary=True)

    files_to_delete = []

    try:

        # Check that the complaint exists

        cursor.execute(
            """
            SELECT image_path, video_path
            FROM complaints
            WHERE complaint_id = %s
            """,
            (complaint_id,)
        )

        complaint = cursor.fetchone()

        if complaint is None:

            flash("Complaint not found.")

        else:

            # Collect all evidence file paths

            cursor.execute(
                """
                SELECT file_path
                FROM complaint_evidence
                WHERE complaint_id = %s
                """,
                (complaint_id,)
            )

            evidence = cursor.fetchall()

            for item in evidence:
                files_to_delete.append(item["file_path"])

            # Also collect any older image/video paths
            # stored directly in the complaints table

            if complaint["image_path"]:
                files_to_delete.append(complaint["image_path"])

            if complaint["video_path"]:
                files_to_delete.append(complaint["video_path"])

            # STEP 1: Delete evidence records

            cursor.execute(
                """
                DELETE FROM complaint_evidence
                WHERE complaint_id = %s
                """,
                (complaint_id,)
            )

            # STEP 2: Delete linked student reports

            cursor.execute(
                """
                DELETE FROM complaint_reports
                WHERE complaint_id = %s
                """,
                (complaint_id,)
            )

            # STEP 3: Delete the main complaint

            cursor.execute(
                """
                DELETE FROM complaints
                WHERE complaint_id = %s
                """,
                (complaint_id,)
            )

            # Commit all database deletions

            db.commit()

            # STEP 4: Delete physical evidence files

            deleted_files = 0

            for file_path in set(files_to_delete):

                filename = os.path.basename(file_path)

                full_path = os.path.join(
                    app.config["UPLOAD_FOLDER"],
                    filename
                )

                if os.path.exists(full_path):

                    os.remove(full_path)
                    deleted_files += 1

            flash(
                "Complaint #" + str(complaint_id)
                + " and all associated evidence deleted successfully."
            )

    except Exception as error:

        db.rollback()

        print("Complaint deletion error:", error)

        flash("Could not delete the complaint. Check the VS Code terminal for details.")

    finally:

        cursor.close()
        db.close()

    return redirect(url_for("admin_dashboard"))



# Administrator logout
@app.route("/admin/logout")
def admin_logout():

    session.clear()

    flash("You have been logged out.")

    return redirect(url_for("home"))



# ==========================================
# STUDENT SUPPORT SYSTEM
# ==========================================

# Student: retrieve all their support conversations

@app.route("/support/conversations", methods=["GET"])
def student_support_conversations():

    if not student_logged_in():
        return jsonify({"error": "Student login required."}), 401

    db = connect_db()

    if db is None:
        return jsonify({"error": "Database connection failed."}), 500

    cursor = db.cursor(dictionary=True)

    try:
        student_id = session["account_id"]

        cursor.execute(
            """
            SELECT
                c.conversation_id,
                c.status,
                c.created_at,
                c.updated_at,

                (
                    SELECT m.message
                    FROM support_messages m
                    WHERE m.conversation_id = c.conversation_id
                    ORDER BY m.message_id DESC
                    LIMIT 1
                ) AS last_message,

                (
                    SELECT COUNT(*)
                    FROM support_messages m
                    WHERE m.conversation_id = c.conversation_id
                    AND m.sender_role = 'admin'
                    AND m.is_read = FALSE
                ) AS unread_count

            FROM support_conversations c
            WHERE c.student_id = %s
            ORDER BY c.updated_at DESC
            """,
            (student_id,)
        )

        conversations = cursor.fetchall()

        return jsonify({"conversations": conversations})

    except Exception as error:
        print("Student support history error:", error)
        return jsonify({"error": "Could not load support history."}), 500

    finally:
        cursor.close()
        db.close()


# Student: create a new support conversation

@app.route("/support/conversations", methods=["POST"])
def create_support_conversation():

    if not student_logged_in():
        return jsonify({"error": "Student login required."}), 401

    db = connect_db()

    if db is None:
        return jsonify({"error": "Database connection failed."}), 500

    cursor = db.cursor()

    try:
        cursor.execute(
            """
            INSERT INTO support_conversations (student_id)
            VALUES (%s)
            """,
            (session["account_id"],)
        )

        conversation_id = cursor.lastrowid

        db.commit()

        return jsonify({
            "success": True,
            "conversation_id": conversation_id,
            "status": "Open"
        }), 201

    except Exception as error:
        db.rollback()
        print("Create support conversation error:", error)
        return jsonify({"error": "Could not create conversation."}), 500

    finally:
        cursor.close()
        db.close()


# Student: retrieve messages or send a message
# Only the owner of the conversation can access it.

@app.route(
    "/support/conversations/<int:conversation_id>/messages",
    methods=["GET", "POST"]
)
def student_conversation_messages(conversation_id):

    if not student_logged_in():
        return jsonify({"error": "Student login required."}), 401

    db = connect_db()

    if db is None:
        return jsonify({"error": "Database connection failed."}), 500

    cursor = db.cursor(dictionary=True)

    try:
        student_id = session["account_id"]

        cursor.execute(
            """
            SELECT conversation_id, status
            FROM support_conversations
            WHERE conversation_id = %s
            AND student_id = %s
            """,
            (conversation_id, student_id)
        )

        conversation = cursor.fetchone()

        if conversation is None:
            return jsonify({"error": "Conversation not found."}), 404

        # Retrieve messages
        if request.method == "GET":

            cursor.execute(
                """
                SELECT message_id, sender_role, message, created_at
                FROM support_messages
                WHERE conversation_id = %s
                ORDER BY created_at ASC, message_id ASC
                """,
                (conversation_id,)
            )

            messages = cursor.fetchall()

            # Mark administrator messages as read
            cursor.execute(
                """
                UPDATE support_messages
                SET is_read = TRUE
                WHERE conversation_id = %s
                AND sender_role = 'admin'
                """,
                (conversation_id,)
            )

            db.commit()

            return jsonify({
                "conversation_id": conversation_id,
                "status": conversation["status"],
                "messages": messages
            })

        # Send a student message
        data = request.get_json(silent=True) or {}
        message = data.get("message", "").strip()

        if not message:
            return jsonify({"error": "Message cannot be empty."}), 400

        if len(message) > 2000:
            return jsonify({"error": "Message is too long."}), 400

        if conversation["status"] == "Resolved":
            return jsonify({
                "error": "This conversation has been resolved. Start a new conversation to contact support again."
            }), 403

        cursor.execute(
            """
            INSERT INTO support_messages
            (conversation_id, sender_role, message)
            VALUES (%s, 'student', %s)
            """,
            (conversation_id, message)
        )

        cursor.execute(
            """
            UPDATE support_conversations
            SET updated_at = CURRENT_TIMESTAMP
            WHERE conversation_id = %s
            """,
            (conversation_id,)
        )

        db.commit()

        return jsonify({
            "success": True,
            "message": "Message sent."
        })

    except Exception as error:
        db.rollback()
        print("Student support message error:", error)
        return jsonify({"error": "Could not process your message."}), 500

    finally:
        cursor.close()
        db.close()


# ==========================================
# ADMIN SUPPORT SYSTEM
# ==========================================

# Administrator support inbox page

@app.route("/admin/support")
def admin_support_page():

    if not admin_logged_in():
        return redirect(url_for("login"))

    return render_template("admin_support.html")


# Admin: view all student conversations

@app.route("/admin/support/conversations")
def admin_support_conversations():

    if not admin_logged_in():
        return jsonify({"error": "Administrator login required."}), 401

    db = connect_db()

    if db is None:
        return jsonify({"error": "Database connection failed."}), 500

    cursor = db.cursor(dictionary=True)

    try:
        cursor.execute(
            """
            SELECT
                c.conversation_id,
                c.student_id,
                u.full_name,
                c.status,
                c.created_at,
                c.updated_at,

                (
                    SELECT m.message
                    FROM support_messages m
                    WHERE m.conversation_id = c.conversation_id
                    ORDER BY m.message_id DESC
                    LIMIT 1
                ) AS last_message,

                (
                    SELECT COUNT(*)
                    FROM support_messages m
                    WHERE m.conversation_id = c.conversation_id
                    AND m.sender_role = 'student'
                    AND m.is_read = FALSE
                ) AS unread_count

            FROM support_conversations c

            JOIN users u
                ON c.student_id = u.account_id

            ORDER BY c.updated_at DESC
            """
        )

        conversations = cursor.fetchall()

        return jsonify({"conversations": conversations})

    except Exception as error:
        print("Admin support inbox error:", error)
        return jsonify({"error": "Could not load support conversations."}), 500

    finally:
        cursor.close()
        db.close()


# Admin: retrieve messages from a particular conversation

@app.route("/admin/support/<int:conversation_id>/messages")
def admin_support_messages(conversation_id):

    if not admin_logged_in():
        return jsonify({"error": "Administrator login required."}), 401

    db = connect_db()

    if db is None:
        return jsonify({"error": "Database connection failed."}), 500

    cursor = db.cursor(dictionary=True)

    try:
        cursor.execute(
            """
            SELECT conversation_id, student_id, status
            FROM support_conversations
            WHERE conversation_id = %s
            """,
            (conversation_id,)
        )

        conversation = cursor.fetchone()

        if conversation is None:
            return jsonify({"error": "Conversation not found."}), 404

        cursor.execute(
            """
            SELECT message_id, sender_role, message, created_at
            FROM support_messages
            WHERE conversation_id = %s
            ORDER BY created_at ASC, message_id ASC
            """,
            (conversation_id,)
        )

        messages = cursor.fetchall()

        # Mark student messages as read by the administrator
        cursor.execute(
            """
            UPDATE support_messages
            SET is_read = TRUE
            WHERE conversation_id = %s
            AND sender_role = 'student'
            """,
            (conversation_id,)
        )

        db.commit()

        return jsonify({
            "conversation": conversation,
            "messages": messages
        })

    except Exception as error:
        db.rollback()
        print("Admin support messages error:", error)
        return jsonify({"error": "Could not load conversation."}), 500

    finally:
        cursor.close()
        db.close()


# Admin: send a reply

@app.route(
    "/admin/support/<int:conversation_id>/messages",
    methods=["POST"]
)
def admin_send_support_message(conversation_id):

    if not admin_logged_in():
        return jsonify({"error": "Administrator login required."}), 401

    data = request.get_json(silent=True) or {}
    message = data.get("message", "").strip()

    if not message:
        return jsonify({"error": "Message cannot be empty."}), 400

    if len(message) > 2000:
        return jsonify({"error": "Message is too long."}), 400

    db = connect_db()

    if db is None:
        return jsonify({"error": "Database connection failed."}), 500

    cursor = db.cursor(dictionary=True)

    try:
        cursor.execute(
            """
            SELECT status
            FROM support_conversations
            WHERE conversation_id = %s
            """,
            (conversation_id,)
        )

        conversation = cursor.fetchone()

        if conversation is None:
            return jsonify({"error": "Conversation not found."}), 404

        if conversation["status"] != "Open":
            return jsonify({
                "error": "This conversation is resolved. Reopen it before replying."
            }), 403

        cursor.execute(
            """
            INSERT INTO support_messages
            (conversation_id, sender_role, message)
            VALUES (%s, 'admin', %s)
            """,
            (conversation_id, message)
        )

        cursor.execute(
            """
            UPDATE support_conversations
            SET updated_at = CURRENT_TIMESTAMP
            WHERE conversation_id = %s
            """,
            (conversation_id,)
        )

        db.commit()

        return jsonify({
            "success": True,
            "message": "Reply sent."
        })

    except Exception as error:
        db.rollback()
        print("Admin support reply error:", error)
        return jsonify({"error": "Could not send reply."}), 500

    finally:
        cursor.close()
        db.close()


# Admin: resolve or reopen a conversation

@app.route(
    "/admin/support/<int:conversation_id>/status",
    methods=["POST"]
)
def admin_update_support_status(conversation_id):

    if not admin_logged_in():
        return jsonify({"error": "Administrator login required."}), 401

    data = request.get_json(silent=True) or {}
    new_status = data.get("status")

    if new_status not in ["Open", "Resolved"]:
        return jsonify({"error": "Invalid conversation status."}), 400

    db = connect_db()

    if db is None:
        return jsonify({"error": "Database connection failed."}), 500

    cursor = db.cursor(dictionary=True)

    try:
        # Check existence separately. This avoids treating an unchanged
        # status as a missing conversation.

        cursor.execute(
            """
            SELECT conversation_id
            FROM support_conversations
            WHERE conversation_id = %s
            """,
            (conversation_id,)
        )

        if cursor.fetchone() is None:
            return jsonify({"error": "Conversation not found."}), 404

        cursor.execute(
            """
            UPDATE support_conversations
            SET status = %s,
                updated_at = CURRENT_TIMESTAMP
            WHERE conversation_id = %s
            """,
            (new_status, conversation_id)
        )

        db.commit()

        return jsonify({
            "success": True,
            "status": new_status
        })

    except Exception as error:
        db.rollback()
        print("Support status update error:", error)
        return jsonify({"error": "Could not update conversation status."}), 500

    finally:
        cursor.close()
        db.close()


# Admin: permanently delete a conversation and all its messages

@app.route(
    "/admin/support/<int:conversation_id>/delete",
    methods=["POST"]
)
def admin_delete_support_conversation(conversation_id):

    if not admin_logged_in():
        return jsonify({"error": "Administrator login required."}), 401

    db = connect_db()

    if db is None:
        return jsonify({"error": "Database connection failed."}), 500

    cursor = db.cursor()

    try:
        cursor.execute(
            """
            DELETE FROM support_conversations
            WHERE conversation_id = %s
            """,
            (conversation_id,)
        )

        if cursor.rowcount == 0:
            db.rollback()
            return jsonify({"error": "Conversation not found."}), 404

        # support_messages are automatically deleted because the
        # foreign key uses ON DELETE CASCADE.

        db.commit()

        return jsonify({
            "success": True,
            "message": "Conversation deleted."
        })

    except Exception as error:
        db.rollback()
        print("Support conversation deletion error:", error)
        return jsonify({"error": "Could not delete conversation."}), 500

    finally:
        cursor.close()
        db.close()


if __name__ == "__main__":

    app.run(debug=True)
