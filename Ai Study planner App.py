import json, math, os, threading
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AI Study Planner</title>
<style>
  * { box-sizing: border-box; }
  body { margin: 0; font-family: "Segoe UI", Verdana, sans-serif; background: #EEF6FD; color: #0B2F52; }
  header { background: linear-gradient(120deg, #0B3A63, #1673B8); color: #fff; text-align: center; padding: 24px; border-bottom: 8px solid #FF6B5E; }
  main { max-width: 760px; margin: auto; padding: 16px; }
  .card { background: #fff; border-radius: 14px; padding: 16px; margin-bottom: 14px; box-shadow: 0 4px 14px #0b3a6318; }
  .row { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 10px; }
  .row label { flex: 1 1 130px; font-size: 13px; }
  input, select { width: 100%; padding: 10px; border: 1px solid #A9C9E4; border-radius: 8px; font: inherit; }
  button { background: #0B3A63; color: #fff; border: 0; border-radius: 8px; padding: 10px 18px; cursor: pointer; }
  button.alt { background: #FF6B5E; color: #2b0805; }
  .bar { height: 20px; background: #D5E7F6; border-radius: 10px; overflow: hidden; }
  #fill { height: 100%; width: 0; background: #FF6B5E; }
  .item { display: flex; gap: 10px; padding: 8px 0; border-top: 1px solid #E3EEF8; }
  .item input { width: 20px; }
  .done span { text-decoration: line-through; opacity: .55; }
  #msg { font-weight: bold; min-height: 24px; color: #B3261E; }
  footer { text-align: center; padding: 18px; }
</style>
</head>
<body>
<header><h1>AI Study Planner</h1>Tell me your exams, and get a day-by-day timetable.</header>
<main>
  <div class="card">
    <h2>Your subjects</h2>
    <div id="subjects"></div>
    <button class="alt" onclick="addRow()">+ Add subject</button>
    <div class="row"><label>Study hours per day<input id="hours" type="number" min="1" max="10" value="3"></label></div>
    <button onclick="makePlan()">Make my plan</button>
    <div id="msg" role="status"></div>
  </div>
  <div class="card"><h2 id="percent">Progress: 0%</h2><div class="bar"><div id="fill"></div></div></div>
  <div id="plan"></div>
</main>
<footer>M.Shaheryar, Creator of App</footer>
<script>
let sessions = [];
const $ = id => document.getElementById(id);
const esc = t => String(t).replace(/[&<>"']/g, c => "&#" + c.charCodeAt(0) + ";");

function addRow() {
  const row = document.createElement("div");
  row.className = "row";
  row.innerHTML = `<label>Subject<input class="name" placeholder="Machine Learning"></label>
    <label>Exam date<input class="exam" type="date"></label>
    <label>Difficulty<select class="hard"><option value="1">Easy</option><option value="2" selected>Medium</option><option value="3">Hard</option></select></label>
    <label>My confidence<select class="sure"><option value="1">Low</option><option value="3" selected>Medium</option><option value="5">High</option></select></label>`;
  $("subjects").appendChild(row);
}
async function api(path, body) {
  const options = body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {};
  const res = await fetch(path, options);
  const data = await res.json();
  if (data.error) throw new Error(data.error);
  return data;
}
async function makePlan() {
  const subjects = [...document.querySelectorAll("#subjects .row")]
    .map(r => ({ name: r.querySelector(".name").value, exam: r.querySelector(".exam").value,
                 hard: r.querySelector(".hard").value, sure: r.querySelector(".sure").value }))
    .filter(s => s.name.trim() || s.exam);
  try {
    sessions = (await api("/api/plan", { subjects, hours: $("hours").value })).sessions;
    $("msg").textContent = "";
    draw();
  } catch (e) { $("msg").textContent = e.message; }
}
async function tick(id, done) {
  try {
    sessions = (await api("/api/done", { id, done })).sessions;
    draw();
  } catch (e) { $("msg").textContent = e.message; }
}
function draw() {
  const done = sessions.filter(s => s.done).length;
  const percent = sessions.length ? Math.round(done / sessions.length * 100) : 0;
  $("percent").textContent = `Progress: ${percent}% (${done} of ${sessions.length} hours)`;
  $("fill").style.width = percent + "%";
  let html = "", day = "";
  for (const s of sessions) {
    if (s.date !== day) {
      html += (day ? "</div>" : "") + `<div class="card"><h3>${new Date(s.date + "T00:00").toDateString()}</h3>`;
      day = s.date;
    }
    html += `<label class="item ${s.done ? "done" : ""}"><input type="checkbox" ${s.done ? "checked" : ""}
      onchange="tick(${s.id}, this.checked)"><span><b>${esc(s.subject)}</b>: ${esc(s.task)} (1 hour)</span></label>`;
  }
  $("plan").innerHTML = html + (day ? "</div>" : "");
}
addRow(); addRow();
api("/api/data").then(d => { sessions = d.sessions; draw(); });
</script>
</body>
</html>"""

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "study_plan.json")
LOCK = threading.Lock()
TASKS = ["Learn the concepts", "Solve practice questions", "Recall from memory, then check notes"]


def load():
    if os.path.exists(DATA):
        with open(DATA, encoding="utf-8") as f:
            return json.load(f)
    return []


def save(sessions):
    with open(DATA, "w", encoding="utf-8") as f:
        json.dump(sessions, f, indent=2)


def make_plan(subjects, hours):
    """Smart scheduler: hard, weak and urgent subjects get more hours."""
    today = date.today()
    hours = int(hours)
    if not 1 <= hours <= 10:
        raise ValueError("Study hours must be from 1 to 10")
    if not 1 <= len(subjects) <= 12:
        raise ValueError("Add 1 to 12 subjects")
    items = []
    for s in subjects:
        name = s["name"].strip()
        if not name or not s["exam"]:
            raise ValueError("Each subject needs a name and an exam date")
        exam = date.fromisoformat(s["exam"])
        if not 1 <= (exam - today).days <= 120:
            raise ValueError("Exam dates must be 1 to 120 days from today")
        hard, sure = int(s["hard"]), int(s["sure"])
        if hard not in (1, 2, 3) or sure not in (1, 3, 5):
            raise ValueError("Choose difficulty and confidence from the list")
        items.append({"name": name, "exam": exam, "weight": hard * (6 - sure), "given": 0})

    sessions, day = [], today
    while day < max(i["exam"] for i in items):
        for _ in range(hours):
            open_items = [i for i in items if i["exam"] > day]

            def score(i):
                left = (i["exam"] - day).days
                boost = 3 if left == 1 else 1
                return boost * i["weight"] / math.sqrt(left) / (1 + i["given"])

            best = max(open_items, key=score)
            task = "Final revision" if (best["exam"] - day).days == 1 else TASKS[best["given"] % 3]
            best["given"] += 1
            sessions.append({"id": len(sessions), "date": day.isoformat(),
                             "subject": best["name"], "task": task, "done": False})
        day += timedelta(days=1)
    return sessions


class Handler(BaseHTTPRequestHandler):
    def send(self, content, kind="application/json", code=200):
        if not isinstance(content, str):
            content = json.dumps(content)
        body = content.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/data":
            with LOCK:
                return self.send({"sessions": load()})
        self.send(PAGE, "text/html")

    def do_POST(self):
        try:
            size = int(self.headers.get("Content-Length", 0))
            if self.headers.get("Content-Type") != "application/json" or not 0 < size <= 20000:
                raise ValueError("Invalid request")
            data = json.loads(self.rfile.read(size))
            with LOCK:
                if self.path == "/api/plan":
                    sessions = make_plan(data["subjects"], data["hours"])
                elif self.path == "/api/done":
                    sessions = load()
                    number = int(data["id"])
                    if not 0 <= number < len(sessions):
                        raise ValueError("Session not found. Refresh the page.")
                    sessions[number]["done"] = bool(data["done"])
                else:
                    raise ValueError("Unknown request")
                save(sessions)
            self.send({"sessions": sessions})
        except ValueError as e:
            self.send({"error": str(e)}, code=400)
        except (KeyError, TypeError, AttributeError):
            self.send({"error": "Please fill all fields correctly"}, code=400)


print("Open http://localhost:8000 in your browser (press Ctrl+C to stop)")
ThreadingHTTPServer(("localhost", 8000), Handler).serve_forever()