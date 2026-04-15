import io
import sqlite3
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd
import qrcode
from flask import (
    Flask,
    Response,
    flash,
    redirect,
    render_template_string,
    request,
    send_file,
    url_for,
)

APP_TITLE = "교육 출석 관리"
DB_PATH = "attendance.db"
TIMEZONE = ZoneInfo("Asia/Seoul")

app = Flask(__name__)
app.secret_key = "change-this-secret-key"


def now_str():
    return datetime.now(TIMEZONE).strftime("%Y-%m-%d %H:%M:%S")


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def normalize_phone(phone: str) -> str:
    if not phone:
        return ""
    return "".join(ch for ch in str(phone) if ch.isdigit())


def last4(phone: str) -> str:
    p = normalize_phone(phone)
    return p[-4:] if len(p) >= 4 else p


def init_db():
    conn = get_conn()
    cur = conn.cursor()

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS trainees (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            department TEXT,
            title TEXT,
            phone TEXT,
            email TEXT,
            created_at TEXT NOT NULL
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_name TEXT NOT NULL,
            session_token TEXT NOT NULL UNIQUE,
            qr_enabled INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS attendance (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id INTEGER NOT NULL,
            trainee_id INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT '출석',
            checked_in_at TEXT NOT NULL,
            method TEXT NOT NULL DEFAULT 'QR',
            UNIQUE(session_id, trainee_id),
            FOREIGN KEY(session_id) REFERENCES sessions(id),
            FOREIGN KEY(trainee_id) REFERENCES trainees(id)
        )
        """
    )

    conn.commit()

    cur.execute("SELECT COUNT(*) AS cnt FROM sessions")
    count = cur.fetchone()["cnt"]
    if count == 0:
        cur.execute(
            "INSERT INTO sessions (session_name, session_token, qr_enabled, created_at) VALUES (?, ?, ?, ?)",
            ("기본 교육", str(uuid.uuid4()), 1, now_str()),
        )
        conn.commit()

    conn.close()


def get_default_session():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT * FROM sessions ORDER BY id ASC LIMIT 1")
    row = cur.fetchone()
    conn.close()
    return row


def get_session_by_token(token: str):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT * FROM sessions WHERE session_token = ?", (token,))
    row = cur.fetchone()
    conn.close()
    return row


def build_qr_url(token: str):
    base = request.host_url.rstrip("/")
    return f"{base}/checkin/{token}"


@app.route("/")
def home():
    session = get_default_session()
    conn = get_conn()
    cur = conn.cursor()

    cur.execute(
        """
        SELECT t.*, a.status, a.checked_in_at
        FROM trainees t
        LEFT JOIN attendance a
          ON t.id = a.trainee_id AND a.session_id = ?
        ORDER BY t.name COLLATE NOCASE ASC
        """,
        (session["id"],),
    )
    trainees = cur.fetchall()

    cur.execute("SELECT COUNT(*) AS total FROM trainees")
    total = cur.fetchone()["total"]

    cur.execute("SELECT COUNT(*) AS attended FROM attendance WHERE session_id = ?", (session["id"],))
    attended = cur.fetchone()["attended"]

    conn.close()

    qr_url = request.host_url.rstrip("/") + url_for("qr_image", token=session["session_token"])
    checkin_url = request.host_url.rstrip("/") + url_for("checkin_page", token=session["session_token"])

    html = """
    <!doctype html>
    <html lang="ko">
    <head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <title>{{ title }}</title>
        <style>
            body { font-family: Arial, sans-serif; margin: 24px; background: #f7f9fc; color: #222; }
            .wrap { max-width: 1300px; margin: 0 auto; }
            h1 { margin-bottom: 10px; }
            .grid { display: grid; grid-template-columns: 1.1fr 1.2fr 1fr; gap: 18px; align-items: start; }
            .card { background: white; border-radius: 16px; padding: 18px; box-shadow: 0 6px 18px rgba(0,0,0,0.08); }
            .stat { font-size: 28px; font-weight: bold; }
            .muted { color: #666; font-size: 14px; }
            input, button, select { width: 100%; padding: 10px 12px; margin-top: 8px; border: 1px solid #d0d7de; border-radius: 10px; box-sizing: border-box; }
            button { cursor: pointer; background: #1f6feb; color: white; border: none; font-weight: bold; }
            .row { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
            table { width: 100%; border-collapse: collapse; margin-top: 10px; background: white; }
            th, td { padding: 10px; border-bottom: 1px solid #eee; font-size: 14px; text-align: left; }
            th { background: #f2f4f7; position: sticky; top: 0; }
            .badge { display: inline-block; padding: 5px 10px; border-radius: 999px; font-size: 12px; font-weight: bold; }
            .ok { background: #e8f7e8; color: #1f7a1f; }
            .no { background: #f4f4f4; color: #666; }
            .flash { background: #fff7d6; border: 1px solid #f5d565; padding: 12px; border-radius: 10px; margin-bottom: 16px; }
            .toolbar { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 8px; }
            .toolbar a { text-decoration: none; background: #eef3ff; padding: 8px 12px; border-radius: 10px; color: #1144aa; font-size: 14px; }
            img.qr { width: 100%; max-width: 260px; border: 1px solid #eee; border-radius: 12px; }
            .table-box { max-height: 620px; overflow: auto; border-radius: 14px; }
            .small { font-size: 12px; color: #777; }
        </style>
    </head>
    <body>
    <div class="wrap">
        <h1>{{ title }}</h1>
        <p class="muted">교육장에 비치된 QR을 교육생이 휴대폰으로 스캔한 뒤 본인 확인을 하면, 출석이 즉시 반영됩니다.</p>

        {% with messages = get_flashed_messages() %}
          {% if messages %}
            {% for m in messages %}
              <div class="flash">{{ m }}</div>
            {% endfor %}
          {% endif %}
        {% endwith %}

        <div class="grid">
            <div class="card">
                <h3>교육생 직접 등록</h3>
                <form method="post" action="{{ url_for('add_trainee') }}">
                    <input name="name" placeholder="성명" required>
                    <input name="department" placeholder="소속">
                    <input name="title" placeholder="호칭">
                    <input name="phone" placeholder="핸드폰 번호">
                    <input name="email" placeholder="이메일 주소">
                    <button type="submit">교육생 추가</button>
                </form>
                <div class="toolbar">
                    <a href="{{ url_for('download_template') }}">엑셀 양식 다운로드</a>
                    <a href="{{ url_for('home') }}">화면 새로고침</a>
                </div>
                <hr style="margin:18px 0; border:none; border-top:1px solid #eee;">
                <h3>엑셀 업로드</h3>
                <form method="post" action="{{ url_for('upload_excel') }}" enctype="multipart/form-data">
                    <input type="file" name="file" accept=".xlsx,.xls" required>
                    <button type="submit">엑셀 업로드</button>
                </form>
                <p class="small">엑셀 컬럼명: 성명 / 소속 / 호칭 / 핸드폰 번호 / 이메일주소</p>
            </div>

            <div class="card">
                <h3>실시간 현황</h3>
                <div class="row">
                    <div>
                        <div class="muted">전체 교육생</div>
                        <div class="stat">{{ total }}</div>
                    </div>
                    <div>
                        <div class="muted">출석 완료</div>
                        <div class="stat">{{ attended }}</div>
                    </div>
                </div>
                <p class="muted">교육명: <b>{{ session['session_name'] }}</b></p>
                <p class="muted">※ 입력창 내용이 사라지지 않도록 자동 새로고침은 껐습니다. 새로고침이 필요하면 아래 버튼이나 브라우저 새로고침을 눌러 주세요.</p>
                <p class="muted">출석 링크: <a href="{{ checkin_url }}" target="_blank">{{ checkin_url }}</a></p>
                <div class="toolbar">
                    <a href="{{ url_for('export_attendance_excel', session_id=session['id']) }}">출석이력 엑셀 다운로드</a>
                    <a href="{{ url_for('toggle_qr', session_id=session['id']) }}">
                        {% if session['qr_enabled'] %}QR 인증 닫기{% else %}QR 인증 열기{% endif %}
                    </a>
                    <a href="{{ url_for('reset_attendance', session_id=session['id']) }}" onclick="return confirm('출석 기록을 모두 초기화할까요?');">출석 초기화</a>
                </div>
            </div>

            <div class="card" style="text-align:center;">
                <h3>교육장 QR</h3>
                <img class="qr" src="{{ qr_url }}" alt="QR">
                <p class="small">교육장에 이 QR을 띄워두면 됩니다.</p>
                <p class="small">※ 동일 장소의 QR 스캔만으로는 대리출석을 100% 막기 어렵기 때문에, 본인 이름 + 휴대폰 뒤 4자리 확인 절차를 넣었습니다.</p>
            </div>
        </div>

        <div class="card" style="margin-top:18px;">
            <h3>교육생 리스트</h3>
            <div class="table-box">
                <table>
                    <thead>
                        <tr>
                            <th>성명</th>
                            <th>소속</th>
                            <th>호칭</th>
                            <th>핸드폰 번호</th>
                            <th>이메일주소</th>
                            <th>출석상태</th>
                            <th>출석시간</th>
                            <th>관리</th>
                        </tr>
                    </thead>
                    <tbody>
                        {% for t in trainees %}
                        <tr>
                            <td>{{ t['name'] }}</td>
                            <td>{{ t['department'] or '' }}</td>
                            <td>{{ t['title'] or '' }}</td>
                            <td>{{ t['phone'] or '' }}</td>
                            <td>{{ t['email'] or '' }}</td>
                            <td>
                                {% if t['status'] == '출석' %}
                                    <span class="badge ok">출석</span>
                                {% else %}
                                    <span class="badge no">미출석</span>
                                {% endif %}
                            </td>
                            <td>{{ t['checked_in_at'] or '' }}</td>
                            <td>
                                <div style="display:flex; gap:6px; flex-wrap:wrap;">
                                    <a href="{{ url_for('edit_trainee', trainee_id=t['id']) }}" style="text-decoration:none; background:#ffc107; color:#222; padding:6px 10px; border-radius:8px; font-size:13px;">수정</a>
                                    <form method="post" action="{{ url_for('delete_trainee', trainee_id=t['id']) }}" onsubmit="return confirm('이 교육생을 삭제할까요?');">
                                        <button type="submit" style="width:auto; padding:6px 10px; margin-top:0; background:#dc3545;">삭제</button>
                                    </form>
                                </div>
                            </td>
                        </tr>
                        {% endfor %}
                    </tbody>
                </table>
            </div>
        </div>
    </div>
    </body>
    </html>
    """
    return render_template_string(
        html,
        title=APP_TITLE,
        trainees=trainees,
        session=session,
        total=total,
        attended=attended,
        qr_url=qr_url,
        checkin_url=checkin_url,
    )


@app.route("/add-trainee", methods=["POST"])
def add_trainee():
    name = request.form.get("name", "").strip()
    department = request.form.get("department", "").strip()
    title = request.form.get("title", "").strip()
    phone = request.form.get("phone", "").strip()
    email = request.form.get("email", "").strip()

    if not name:
        flash("성명은 필수입니다.")
        return redirect(url_for("home"))

    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO trainees (name, department, title, phone, email, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (name, department, title, phone, email, now_str()),
    )
    conn.commit()
    conn.close()

    flash(f"{name} 교육생이 추가되었습니다.")
    return redirect(url_for("home"))


@app.route("/upload-excel", methods=["POST"])
def upload_excel():
    file = request.files.get("file")
    if not file:
        flash("엑셀 파일을 선택해 주세요.")
        return redirect(url_for("home"))

    try:
        df = pd.read_excel(file)
    except Exception as e:
        flash(f"엑셀 파일을 읽는 중 오류가 발생했습니다: {e}")
        return redirect(url_for("home"))

    expected = ["성명", "소속", "호칭", "핸드폰 번호", "이메일주소"]
    missing = [c for c in expected if c not in df.columns]
    if missing:
        flash(f"필수 컬럼이 없습니다: {', '.join(missing)}")
        return redirect(url_for("home"))

    conn = get_conn()
    cur = conn.cursor()
    added = 0

    for _, row in df.iterrows():
        name = str(row.get("성명", "")).strip()
        if not name or name == "nan":
            continue

        department = str(row.get("소속", "")).strip()
        title = str(row.get("호칭", "")).strip()
        phone = str(row.get("핸드폰 번호", "")).strip()
        email = str(row.get("이메일주소", "")).strip()

        cur.execute(
            "INSERT INTO trainees (name, department, title, phone, email, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (
                name,
                "" if department == "nan" else department,
                "" if title == "nan" else title,
                "" if phone == "nan" else phone,
                "" if email == "nan" else email,
                now_str(),
            ),
        )
        added += 1

    conn.commit()
    conn.close()
    flash(f"엑셀 업로드가 완료되었습니다. 총 {added}명이 등록되었습니다.")
    return redirect(url_for("home"))


@app.route("/download-template")
def download_template():
    df = pd.DataFrame(
        [
            {
                "성명": "홍길동",
                "소속": "인사총무팀",
                "호칭": "매니저",
                "핸드폰 번호": "010-1234-5678",
                "이메일주소": "hong@example.com",
            }
        ]
    )
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="교육생목록")
    output.seek(0)
    return send_file(
        output,
        as_attachment=True,
        download_name="교육생_업로드_양식.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@app.route("/export-attendance/<int:session_id>")
def export_attendance_excel(session_id):
    conn = get_conn()
    query = """
        SELECT
            t.name AS 성명,
            t.department AS 소속,
            t.title AS 호칭,
            t.phone AS 핸드폰번호,
            t.email AS 이메일주소,
            COALESCE(a.status, '미출석') AS 출석상태,
            COALESCE(a.checked_in_at, '') AS 출석시간,
            COALESCE(a.method, '') AS 출석방식
        FROM trainees t
        LEFT JOIN attendance a
          ON t.id = a.trainee_id AND a.session_id = ?
        ORDER BY t.name COLLATE NOCASE ASC
    """
    df = pd.read_sql_query(query, conn, params=(session_id,))
    conn.close()

    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="출석이력")
    output.seek(0)
    filename = f"출석이력_{datetime.now(TIMEZONE).strftime('%Y%m%d_%H%M%S')}.xlsx"
    return send_file(
        output,
        as_attachment=True,
        download_name=filename,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@app.route("/qr/<token>")
def qr_image(token):
    session = get_session_by_token(token)
    if not session:
        return "잘못된 QR입니다.", 404

    qr_data = build_qr_url(token)
    img = qrcode.make(qr_data)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return Response(buf.getvalue(), mimetype="image/png")


@app.route("/checkin/<token>", methods=["GET", "POST"])
def checkin_page(token):
    session = get_session_by_token(token)
    if not session:
        return "유효하지 않은 인증 링크입니다.", 404

    if not session["qr_enabled"]:
        return render_template_string(
            """
            <html><body style="font-family:Arial;padding:30px;">
            <h2>현재 QR 출석이 닫혀 있습니다.</h2>
            <p>강사 또는 운영 담당자에게 문의해 주세요.</p>
            </body></html>
            """
        )

    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT id, name, department, title, phone FROM trainees ORDER BY name COLLATE NOCASE ASC")
    trainees = cur.fetchall()

    if request.method == "POST":
        trainee_id = request.form.get("trainee_id", "").strip()
        phone_last4 = request.form.get("phone_last4", "").strip()

        if not trainee_id:
            conn.close()
            return render_template_string(CHECKIN_HTML, trainees=trainees, error="본인 이름을 선택해 주세요.")

        cur.execute("SELECT * FROM trainees WHERE id = ?", (trainee_id,))
        trainee = cur.fetchone()
        if not trainee:
            conn.close()
            return render_template_string(CHECKIN_HTML, trainees=trainees, error="교육생 정보를 찾을 수 없습니다.")

        actual_last4 = last4(trainee["phone"])
        if actual_last4 and phone_last4 != actual_last4:
            conn.close()
            return render_template_string(CHECKIN_HTML, trainees=trainees, error="휴대폰 뒤 4자리가 일치하지 않습니다.")

        cur.execute(
            "SELECT * FROM attendance WHERE session_id = ? AND trainee_id = ?",
            (session["id"], trainee["id"]),
        )
        already = cur.fetchone()
        if already:
            conn.close()
            return render_template_string(
                SUCCESS_HTML,
                name=trainee["name"],
                checked_in_at=already["checked_in_at"],
                already=True,
            )

        checked_in_at = now_str()
        cur.execute(
            "INSERT INTO attendance (session_id, trainee_id, status, checked_in_at, method) VALUES (?, ?, '출석', ?, 'QR')",
            (session["id"], trainee["id"], checked_in_at),
        )
        conn.commit()
        conn.close()
        return render_template_string(SUCCESS_HTML, name=trainee["name"], checked_in_at=checked_in_at, already=False)

    conn.close()
    return render_template_string(CHECKIN_HTML, trainees=trainees, error=None)


@app.route("/toggle-qr/<int:session_id>")
def toggle_qr(session_id):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT qr_enabled FROM sessions WHERE id = ?", (session_id,))
    row = cur.fetchone()
    if row:
        new_value = 0 if row["qr_enabled"] else 1
        cur.execute("UPDATE sessions SET qr_enabled = ? WHERE id = ?", (new_value, session_id))
        conn.commit()
        flash("QR 인증 상태가 변경되었습니다.")
    conn.close()
    return redirect(url_for("home"))


@app.route("/reset-attendance/<int:session_id>")
def reset_attendance(session_id):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("DELETE FROM attendance WHERE session_id = ?", (session_id,))
    conn.commit()
    conn.close()
    flash("출석 기록이 초기화되었습니다.")
    return redirect(url_for("home"))


@app.route("/edit-trainee/<int:trainee_id>", methods=["GET", "POST"])
def edit_trainee(trainee_id):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT * FROM trainees WHERE id = ?", (trainee_id,))
    trainee = cur.fetchone()

    if not trainee:
        conn.close()
        flash("수정할 교육생을 찾을 수 없습니다.")
        return redirect(url_for("home"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        department = request.form.get("department", "").strip()
        title = request.form.get("title", "").strip()
        phone = request.form.get("phone", "").strip()
        email = request.form.get("email", "").strip()

        if not name:
            conn.close()
            return render_template_string(EDIT_HTML, trainee=trainee, error="성명은 필수입니다.")

        cur.execute(
            """
            UPDATE trainees
            SET name = ?, department = ?, title = ?, phone = ?, email = ?
            WHERE id = ?
            """,
            (name, department, title, phone, email, trainee_id),
        )
        conn.commit()
        conn.close()
        flash(f"{name} 교육생 정보가 수정되었습니다.")
        return redirect(url_for("home"))

    conn.close()
    return render_template_string(EDIT_HTML, trainee=trainee, error=None)


@app.route("/delete-trainee/<int:trainee_id>", methods=["POST"])
def delete_trainee(trainee_id):
    conn = get_conn()
    cur = conn.cursor()

    cur.execute("SELECT name FROM trainees WHERE id = ?", (trainee_id,))
    row = cur.fetchone()
    if not row:
        conn.close()
        flash("삭제할 교육생을 찾을 수 없습니다.")
        return redirect(url_for("home"))

    trainee_name = row["name"]
    cur.execute("DELETE FROM attendance WHERE trainee_id = ?", (trainee_id,))
    cur.execute("DELETE FROM trainees WHERE id = ?", (trainee_id,))
    conn.commit()
    conn.close()

    flash(f"{trainee_name} 교육생이 삭제되었습니다.")
    return redirect(url_for("home"))


CHECKIN_HTML = """
<!doctype html>
<html lang="ko">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>QR 출석 인증</title>
    <style>
        body { font-family: Arial, sans-serif; background:#f7f9fc; margin:0; padding:20px; }
        .box { max-width: 520px; margin: 30px auto; background:white; border-radius:16px; padding:22px; box-shadow:0 6px 18px rgba(0,0,0,0.08); }
        h2 { margin-top:0; }
        select, input, button { width:100%; padding:12px; border-radius:10px; border:1px solid #d0d7de; box-sizing:border-box; margin-top:10px; }
        button { background:#1f6feb; color:white; border:none; font-weight:bold; }
        .error { background:#ffe8e8; color:#c62828; padding:10px; border-radius:10px; margin-top:12px; }
        .muted { color:#666; font-size:14px; }
    </style>
</head>
<body>
    <div class="box">
        <h2>교육 출석 인증</h2>
        <p class="muted">본인 이름 선택 후 휴대폰 뒤 4자리를 입력해 주세요.</p>
        <form method="post">
            <select name="trainee_id" required>
                <option value="">이름을 선택하세요</option>
                {% for t in trainees %}
                    <option value="{{ t['id'] }}">{{ t['name'] }} / {{ t['department'] or '-' }} / {{ t['title'] or '-' }}</option>
                {% endfor %}
            </select>
            <input name="phone_last4" maxlength="4" inputmode="numeric" placeholder="휴대폰 뒤 4자리">
            <button type="submit">출석 인증</button>
        </form>
        {% if error %}
            <div class="error">{{ error }}</div>
        {% endif %}
    </div>
</body>
</html>
"""


EDIT_HTML = """
<!doctype html>
<html lang="ko">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>교육생 정보 수정</title>
    <style>
        body { font-family: Arial, sans-serif; background:#f7f9fc; margin:0; padding:20px; }
        .box { max-width: 600px; margin: 30px auto; background:white; border-radius:16px; padding:22px; box-shadow:0 6px 18px rgba(0,0,0,0.08); }
        h2 { margin-top:0; }
        input, button { width:100%; padding:12px; border-radius:10px; border:1px solid #d0d7de; box-sizing:border-box; margin-top:10px; }
        button { background:#1f6feb; color:white; border:none; font-weight:bold; }
        .cancel { display:inline-block; text-decoration:none; text-align:center; background:#6c757d; color:white; padding:12px; border-radius:10px; margin-top:10px; width:100%; box-sizing:border-box; }
        .error { background:#ffe8e8; color:#c62828; padding:10px; border-radius:10px; margin-top:12px; }
    </style>
</head>
<body>
    <div class="box">
        <h2>교육생 정보 수정</h2>
        <form method="post">
            <input name="name" value="{{ trainee['name'] or '' }}" placeholder="성명" required>
            <input name="department" value="{{ trainee['department'] or '' }}" placeholder="소속">
            <input name="title" value="{{ trainee['title'] or '' }}" placeholder="호칭">
            <input name="phone" value="{{ trainee['phone'] or '' }}" placeholder="핸드폰 번호">
            <input name="email" value="{{ trainee['email'] or '' }}" placeholder="이메일 주소">
            <button type="submit">수정 저장</button>
            <a class="cancel" href="{{ url_for('home') }}">취소</a>
        </form>
        {% if error %}
            <div class="error">{{ error }}</div>
        {% endif %}
    </div>
</body>
</html>
"""


SUCCESS_HTML = """
<!doctype html>
<html lang="ko">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>출석 완료</title>
    <style>
        body { font-family: Arial, sans-serif; background:#f7f9fc; margin:0; padding:20px; }
        .box { max-width: 520px; margin: 30px auto; background:white; border-radius:16px; padding:24px; text-align:center; box-shadow:0 6px 18px rgba(0,0,0,0.08); }
        .ok { font-size:26px; font-weight:bold; color:#1f7a1f; }
        .muted { color:#666; }
    </style>
</head>
<body>
    <div class="box">
        {% if already %}
            <div class="ok">이미 출석 처리되었습니다</div>
        {% else %}
            <div class="ok">출석이 완료되었습니다</div>
        {% endif %}
        <p><b>{{ name }}</b> 님</p>
        <p class="muted">처리 시각: {{ checked_in_at }}</p>
    </div>
</body>
</html>
"""


if __name__ == "__main__":
    init_db()
    app.run(debug=False, host="0.0.0.0", port=5000)