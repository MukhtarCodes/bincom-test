from flask import Flask, request, render_template_string
import sqlite3
import csv
import io
import os

app = Flask(__name__)

def load_data():
    conn = sqlite3.connect("bincom.db")
    cur = conn.cursor()

    cur.execute("DROP TABLE IF EXISTS polling_unit")
    cur.execute("DROP TABLE IF EXISTS announced_pu_results")
    cur.execute("DROP TABLE IF EXISTS lga")

    cur.execute("CREATE TABLE polling_unit (uniqueid INTEGER PRIMARY KEY, polling_unit_id INTEGER, ward_id INTEGER, lga_id INTEGER, polling_unit_number TEXT, polling_unit_name TEXT)")
    cur.execute("CREATE TABLE announced_pu_results (result_id INTEGER PRIMARY KEY, polling_unit_uniqueid INTEGER, party_abbreviation TEXT, party_score INTEGER)")
    cur.execute("CREATE TABLE lga (uniqueid INTEGER PRIMARY KEY, lga_id INTEGER, lga_name TEXT, state_id INTEGER)")

    text = open("bincom_test.txt", encoding="utf-8", errors="ignore").read()

    def get_rows(table):
        # Find EXACT table name, not part of another name like polling_unit_uniqueid
        start = text.find("INSERT INTO `" + table + "`")
        if start == -1:
            start = text.find("INSERT INTO " + table + " ")
        if start == -1:
            start = text.find("INSERT INTO " + table + "\n")
        if start == -1:
            print("NOT FOUND:", table)
            return []
        end = text.find(";", start)
        block = text[start:end]
        pos = block.find("VALUES")
        block = block[pos + 6:]
        pieces = block.split("),")
        rows = []
        for p in pieces:
            p = p.strip().strip("(").strip(")").strip()
            if p == "":
                continue
            parts = next(csv.reader(io.StringIO(p)))
            clean = []
            for x in parts:
                x = x.strip()
                if x == "NULL":
                    x = ""
                if x.startswith("'") and x.endswith("'"):
                    x = x[1:-1]
                clean.append(x)
            if not clean[0].isdigit():
                continue
            rows.append(clean)
        print(table, "loaded rows:", len(rows))
        if rows:
            print(table, "first row:", rows[0])
        return rows

    for parts in get_rows("polling_unit"):
        cur.execute("INSERT INTO polling_unit VALUES (?,?,?,?,?,?)", (parts[0], parts[1], parts[2], parts[3], parts[5], parts[6]))
    for parts in get_rows("announced_pu_results"):
        cur.execute("INSERT INTO announced_pu_results VALUES (?,?,?,?)", (parts[0], parts[1], parts[2], parts[3]))
    for parts in get_rows("lga"):
        cur.execute("INSERT INTO lga VALUES (?,?,?,?)", (parts[0], parts[1], parts[2], parts[3]))

    conn.commit()
    conn.close()

load_data()

def get_db():
    conn = sqlite3.connect("bincom.db")
    conn.row_factory = sqlite3.Row
    return conn

@app.route("/")
def home():
    return render_template_string("""
    <h1>Bincom Test - Delta State</h1>
    <ul>
      <li><a href='/q1'>Q1 - Result for One Polling Unit</a></li>
      <li><a href='/q2'>Q2 - Total Result for One LGA</a></li>
      <li><a href='/q3'>Q3 - Add Result for New Polling Unit</a></li>
    </ul>
    """)

@app.route("/q1", methods=["GET", "POST"])
def q1():
    conn = get_db()
    units = conn.execute("SELECT * FROM polling_unit ORDER BY uniqueid").fetchall()
    result = None
    unit_label = ""
    selected = ""
    if request.method == "POST":
        uid = request.form["uniqueid"]
        selected = uid
        unit = conn.execute("SELECT * FROM polling_unit WHERE uniqueid=?", (uid,)).fetchone()
        if unit:
            unit_label = str(unit["uniqueid"]) + " - " + str(unit["polling_unit_number"]) + " - " + str(unit["polling_unit_name"])
            result = conn.execute("SELECT party_abbreviation, party_score FROM announced_pu_results WHERE polling_unit_uniqueid=?", (uid,)).fetchall()
    conn.close()
    return render_template_string("""
    <h2>Q1 - Polling Unit Result</h2>
    <form method="POST">
      <select name="uniqueid">
        {% for u in units %}
          <option value="{{ u['uniqueid'] }}" {% if selected == u['uniqueid']|string %}selected{% endif %}>{{ u['uniqueid'] }} - {{ u['polling_unit_number'] }} - {{ u['polling_unit_name'] }}</option>
        {% endfor %}
      </select>
      <button>Show Result</button>
    </form>
    {% if result is not none and result|length == 0 %}
      <p>No result found for this polling unit in the file.</p>
    {% endif %}
    {% if result %}
      <h3>{{ unit_label }}</h3>
      <table border="1"><tr><th>Party</th><th>Score</th></tr>
      {% for r in result %}
        <tr><td>{{ r['party_abbreviation'] }}</td><td>{{ r['party_score'] }}</td></tr>
      {% endfor %}
      </table>
    {% endif %}
    <p><a href="/">Back</a></p>
    """, units=units, result=result, unit_label=unit_label, selected=selected)

@app.route("/q2", methods=["GET", "POST"])
def q2():
    conn = get_db()
    lgas = conn.execute("SELECT * FROM lga WHERE state_id=25 ORDER BY lga_name").fetchall()
    result = None
    lga_name = ""
    selected = ""
    if request.method == "POST":
        lga_id = request.form["lga_id"]
        selected = lga_id
        lga = conn.execute("SELECT * FROM lga WHERE lga_id=?", (lga_id,)).fetchone()
        if lga:
            lga_name = lga["lga_name"]
        result = conn.execute("""
            SELECT r.party_abbreviation, SUM(r.party_score) as total
            FROM announced_pu_results r
            JOIN polling_unit p ON r.polling_unit_uniqueid = p.uniqueid
            WHERE p.lga_id = ?
            GROUP BY r.party_abbreviation
            ORDER BY total DESC
        """, (lga_id,)).fetchall()
    conn.close()
    return render_template_string("""
    <h2>Q2 - LGA Total Result</h2>
    <form method="POST">
      <select name="lga_id">
        {% for l in lgas %}
          <option value="{{ l['lga_id'] }}" {% if selected == l['lga_id']|string %}selected{% endif %}>{{ l['lga_name'] }}</option>
        {% endfor %}
      </select>
      <button>Show Total</button>
    </form>
    {% if result is not none and result|length == 0 %}
      <p>No result found for this LGA in the file.</p>
    {% endif %}
    {% if result %}
      <h3>{{ lga_name }} - Total</h3>
      <table border="1"><tr><th>Party</th><th>Total Score</th></tr>
      {% for r in result %}
        <tr><td>{{ r['party_abbreviation'] }}</td><td>{{ r['total'] }}</td></tr>
      {% endfor %}
      </table>
    {% endif %}
    <p><a href="/">Back</a></p>
    """, lgas=lgas, result=result, lga_name=lga_name, selected=selected)

@app.route("/q3", methods=["GET", "POST"])
def q3():
    conn = get_db()
    lgas = conn.execute("SELECT * FROM lga WHERE state_id=25 ORDER BY lga_name").fetchall()
    message = ""
    if request.method == "POST":
        name = request.form["name"]
        lga_id = request.form["lga_id"]
        cur = conn.cursor()
        cur.execute("INSERT INTO polling_unit (polling_unit_id, ward_id, lga_id, polling_unit_number, polling_unit_name) VALUES (?,?,?,?,?)", (0, 0, lga_id, name, name))
        new_id = cur.lastrowid
        parties = ["PDP", "DPP", "ACN", "PPA", "CDC", "JP", "ANPP", "LABOUR", "CPP"]
        for party in parties:
            score = request.form.get(party, "0") or "0"
            cur.execute("INSERT INTO announced_pu_results (polling_unit_uniqueid, party_abbreviation, party_score) VALUES (?,?,?)", (new_id, party, int(score)))
        conn.commit()
        message = "Saved. New polling unit: " + name + " (uniqueid " + str(new_id) + ")"
    conn.close()
    return render_template_string("""
    <h2>Q3 - Add New Polling Unit Result</h2>
    {% if message %}<p><b>{{ message }}</b></p>{% endif %}
    <form method="POST">
      Polling Unit Name: <input name="name" required><br><br>
      LGA: <select name="lga_id">{% for l in lgas %}<option value="{{ l['lga_id'] }}">{{ l['lga_name'] }}</option>{% endfor %}</select><br><br>
      {% for p in ["PDP","DPP","ACN","PPA","CDC","JP","ANPP","LABOUR","CPP"] %}
        {{ p }}: <input name="{{ p }}" type="number" value="0"><br>
      {% endfor %}<br>
      <button>Save Result</button>
    </form>
    <p><a href="/">Back</a></p>
    """, lgas=lgas, message=message)

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)