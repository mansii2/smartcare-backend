from flask import Flask, render_template, request, redirect, url_for
import mysql.connector
import smtplib
import os
from email.message import EmailMessage

app = Flask(__name__)

# ---------- DATABASE ----------
def get_db_connection():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="Mansi@02",
        database="smart_queue",
        autocommit=True
    )

# ---------- EMAIL ----------
HOSPITAL_EMAIL = "smartcareplushospital@gmail.com"
EMAIL_PASSWORD = "vsipngysdlrfqmoz"
HOSPITAL_NAME = "SmartCare Plus Hospital"

def send_email(to, subject, body):
    try:
        msg = EmailMessage()
        msg.set_content(body)
        msg["Subject"] = subject
        msg["From"] = HOSPITAL_EMAIL
        msg["To"] = to

        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(HOSPITAL_EMAIL, EMAIL_PASSWORD)
            server.send_message(msg)
    except Exception as e:
        print("Email error:", e)

# ---------- USER ----------
@app.route("/")
def user_form():
    return render_template("user_form.html")


@app.route("/submit", methods=["POST"])
def submit():
    department = request.form["department"]
    name = request.form["name"]
    email = request.form["email"]
    priority = int(request.form.get("priority", 3))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT COALESCE(MAX(token_number), 0) + 1 AS token
        FROM queue
        WHERE department=%s
    """, (department,))
    token = cursor.fetchone()["token"]

    cursor.execute("""
        INSERT INTO queue (department, token_number, name, email, status, priority)
        VALUES (%s, %s, %s, %s, 'Waiting', %s)
    """, (department, token, name, email, priority))

    conn.commit()
    patient_id = cursor.lastrowid

    cursor.close()
    conn.close()

    send_email(
        email,
        f"Token Confirmation - {HOSPITAL_NAME}",
        f"""Hello {name},

Your token has been generated successfully.

Hospital: {HOSPITAL_NAME}
Department: {department}
Your Token Number: {token}

Please wait. You will receive another email when it is your turn.

Regards,
{HOSPITAL_NAME}
"""
    )

    return render_template("status.html",
                           token=token,
                           department=department,
                           name=name,
                           priority=priority,
                           patient_id=patient_id)


# ---------- CANCEL TOKEN ----------
@app.route("/cancel/<int:id>")
def cancel_token(id):
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute(
        "UPDATE queue SET status='Cancelled' WHERE id=%s AND status='Waiting'",
        (id,)
    )
    conn.commit()

    cursor.close()
    conn.close()

    return redirect(url_for("user_form"))


# ---------- ADMIN ----------
@app.route("/admin")
def admin_login():
    return render_template("admin_login.html")


@app.route("/admin_auth", methods=["POST"])
def admin_auth():
    username = request.form["username"]
    password = request.form["password"]

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute(
        "SELECT * FROM admin WHERE username=%s AND password=%s",
        (username, password)
    )
    admin = cursor.fetchone()

    cursor.close()
    conn.close()

    if admin:
        return redirect(url_for("admin_dashboard"))

    return "Invalid Login"


@app.route("/admin/dashboard")
def admin_dashboard():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # ✅ UPDATED: Now shows Waiting + Cancelled
    cursor.execute("""
        SELECT * FROM queue
        WHERE status IN ('Waiting', 'Cancelled')
        ORDER BY department,
                 priority ASC,
                 token_number ASC
    """)
    rows = cursor.fetchall()

    cursor.close()
    conn.close()

    grouped = {}
    for r in rows:
        grouped.setdefault(r["department"], []).append(r)

    return render_template("admin_dashboard.html", grouped=grouped)


# ---------- CALL PATIENT ----------
@app.route("/call/<int:id>")
def call_patient(id):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT * FROM queue WHERE id=%s", (id,))
    patient = cursor.fetchone()

    if patient and patient["status"] == "Waiting":
        cursor.execute(
            "UPDATE queue SET status='Called' WHERE id=%s",
            (id,)
        )
        conn.commit()

        send_email(
            patient["email"],
            f"It's Your Turn Now - {HOSPITAL_NAME}",
            f"""Hello {patient['name']},

It is now your turn.

Hospital: {HOSPITAL_NAME}
Department: {patient['department']}
Token Number: {patient['token_number']}

Please proceed to the consultation room immediately.

Regards,
{HOSPITAL_NAME}
"""
        )

    cursor.close()
    conn.close()

    return redirect(url_for("admin_dashboard"))


# ---------- NO SHOW ----------
@app.route("/noshow/<int:id>")
def mark_no_show(id):
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute(
        "UPDATE queue SET status='No Show' WHERE id=%s",
        (id,)
    )
    conn.commit()

    cursor.close()
    conn.close()

    return redirect(url_for("admin_dashboard"))


# ---------- RESET ----------
@app.route("/reset/<department>")
def reset_department(department):
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute(
        "DELETE FROM queue WHERE department=%s",
        (department,)
    )

    conn.commit()
    cursor.close()
    conn.close()

    return redirect(url_for("admin_dashboard"))


@app.route("/logout")
def logout():
    return redirect(url_for("admin_login"))


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
