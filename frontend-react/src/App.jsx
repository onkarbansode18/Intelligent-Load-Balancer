import { useEffect, useMemo, useState } from "react";

const API_BASE = "http://127.0.0.1:8000/api";

const NAV_ITEMS = [
  { id: "portal", label: "Student Portal" },
  { id: "dashboard", label: "Admin Dashboard" },
];

function App() {
  const [view, setView] = useState("portal");

  const [statusText, setStatusText] = useState("Ready");
  const [portalLogs, setPortalLogs] = useState(["Client started. Waiting for requests..."]);

  const [login, setLogin] = useState({ username: "Aman", password: "pass1234" });
  const [examForm, setExamForm] = useState({
    student_name: "Aman Kumar",
    roll_no: "CS23017",
    subject: "Computer Networks",
    exam_name: "Mid Semester",
    center: "Block A",
  });
  const [resultQuery, setResultQuery] = useState({ roll_no: "CS23017", semester: "5" });

  const [loginResult, setLoginResult] = useState("No login attempt yet");
  const [examResult, setExamResult] = useState("No form submission yet");
  const [resultCard, setResultCard] = useState("Result card will appear here.");

  const [dash, setDash] = useState({ servers: [], metrics: null, generated_at: "" });
  const [dashError, setDashError] = useState("");

  const addLog = (line) => {
    const stamp = new Date().toLocaleTimeString("en-IN", { hour12: false });
    setPortalLogs((prev) => [...prev, `[${stamp}] ${line}`]);
  };

  const sendAction = async (path, payload) => {
    setStatusText(`Sending ${path} request...`);
    const res = await fetch(`${API_BASE}/${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok || data.status !== "ok") {
      throw new Error(data.message || "Request failed");
    }
    return data;
  };

  const handleLogin = async () => {
    try {
      const data = await sendAction("login", login);
      const ok = Boolean(data?.data?.logged_in);
      setLoginResult(`${ok ? "SUCCESS" : "FAILED"} via Server ${data.server_id} (${data.latency_ms} ms)`);
      addLog(`Login processed by Server ${data.server_id}`);
      setStatusText("Login completed");
    } catch (err) {
      setLoginResult(`ERROR: ${err.message}`);
      addLog(`Login failed: ${err.message}`);
      setStatusText("Login failed");
    }
  };

  const handleExamForm = async () => {
    try {
      const data = await sendAction("exam-form", examForm);
      setExamResult(`Form ID ${data?.data?.form_id || "-"} via Server ${data.server_id} (${data.latency_ms} ms)`);
      addLog(`Exam form submitted via Server ${data.server_id}`);
      setStatusText("Exam form submitted");
    } catch (err) {
      setExamResult(`ERROR: ${err.message}`);
      addLog(`Exam form failed: ${err.message}`);
      setStatusText("Exam form failed");
    }
  };

  const handleResult = async () => {
    try {
      const data = await sendAction("result", resultQuery);
      setResultCard(
        [
          "Result Card",
          "-------------------------",
          `Roll Number : ${data?.data?.roll_no}`,
          `Semester    : ${data?.data?.semester}`,
          `Score       : ${data?.data?.score}`,
          `Status      : ${data?.data?.status}`,
          "",
          `Processed by Server ${data.server_id}`,
          `Latency: ${data.latency_ms} ms`,
        ].join("\n")
      );
      addLog(`Result fetched from Server ${data.server_id}`);
      setStatusText("Result fetched");
    } catch (err) {
      setResultCard(`ERROR: ${err.message}`);
      addLog(`Result failed: ${err.message}`);
      setStatusText("Result failed");
    }
  };

  useEffect(() => {
    if (view !== "dashboard") {
      return;
    }

    let active = true;
    const load = async () => {
      try {
        const res = await fetch(`${API_BASE}/dashboard/overview`);
        const data = await res.json();
        if (!res.ok) {
          throw new Error(data.error || "Dashboard fetch failed");
        }
        if (active) {
          setDash(data);
          setDashError("");
        }
      } catch (err) {
        if (active) {
          setDashError(err.message || "Dashboard unavailable");
        }
      }
    };

    load();
    const timer = setInterval(load, 2000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [view]);

  const metricCards = useMemo(() => {
    const m = dash.metrics;
    if (!m) {
      return [];
    }
    return [
      { label: "Total Requests", value: m.total_requests },
      { label: "Success Rate", value: `${m.success_rate}%` },
      { label: "Avg Latency", value: `${m.avg_latency_ms}ms` },
      { label: "Failed Requests", value: m.failed_requests },
    ];
  }, [dash.metrics]);

  const activeServers = dash.servers.filter((s) => s.healthy).length;

  return (
    <div className="app">
      <header className="hero">
        <div className="hero-text">
          <h1 style={{ textAlign: "center" }}>Intelligent Load Balancer</h1>
          <p>Next-Generation Request Distribution & Server Management System</p>
        </div>
      </header>

      <nav className="nav">
        {NAV_ITEMS.map((item) => (
          <button
            key={item.id}
            className={view === item.id ? "nav-btn active" : "nav-btn"}
            onClick={() => setView(item.id)}
          >
            {item.label}
          </button>
        ))}
      </nav>

      {view === "portal" && (
        <section className="grid two-col">
          <div className="card">
            <h2>Student Service Portal</h2>
            <p className="muted">Access university services with intelligent request routing. Each request is automatically distributed across available backend servers.</p>

            <div className="module-grid">
              <div className="module">
                <h3>Login</h3>
                <label>Username</label>
                <input value={login.username} onChange={(e) => setLogin({ ...login, username: e.target.value })} />
                <label>Password</label>
                <input
                  type="password"
                  value={login.password}
                  onChange={(e) => setLogin({ ...login, password: e.target.value })}
                />
                <button onClick={handleLogin}>Login</button>
                <p className="status-line">{loginResult}</p>
              </div>

              <div className="module">
                <h3>Exam Form</h3>
                <label>Student Name</label>
                <input
                  value={examForm.student_name}
                  onChange={(e) => setExamForm({ ...examForm, student_name: e.target.value })}
                />
                <label>Roll Number</label>
                <input value={examForm.roll_no} onChange={(e) => setExamForm({ ...examForm, roll_no: e.target.value })} />
                <label>Subject</label>
                <input value={examForm.subject} onChange={(e) => setExamForm({ ...examForm, subject: e.target.value })} />
                <label>Exam Name</label>
                <input value={examForm.exam_name} onChange={(e) => setExamForm({ ...examForm, exam_name: e.target.value })} />
                <label>Center</label>
                <input value={examForm.center} onChange={(e) => setExamForm({ ...examForm, center: e.target.value })} />
                <button onClick={handleExamForm}>Submit Form</button>
                <p className="status-line">{examResult}</p>
              </div>

              <div className="module wide">
                <h3>Result</h3>
                <div className="inline-row">
                  <div>
                    <label>Roll Number</label>
                    <input
                      value={resultQuery.roll_no}
                      onChange={(e) => setResultQuery({ ...resultQuery, roll_no: e.target.value })}
                    />
                  </div>
                  <div>
                    <label>Semester</label>
                    <input
                      value={resultQuery.semester}
                      onChange={(e) => setResultQuery({ ...resultQuery, semester: e.target.value })}
                    />
                  </div>
                </div>
                <button onClick={handleResult}>Fetch Result</button>
                <pre>{resultCard}</pre>
              </div>
            </div>

            <div className="footer-status">Portal status: {statusText}</div>
          </div>

          <div className="card dark">
            <h2>Client Request Log</h2>
            <div className="log-window">
              {portalLogs.map((line, idx) => (
                <div key={`${line}-${idx}`}>{line}</div>
              ))}
            </div>
          </div>
        </section>
      )}

      {view === "dashboard" && (
        <section className="grid two-col">
          <div className="card">
            <h2>Load Balancer Dashboard</h2>
            <p className="muted">Real-time monitoring of server health, load distribution, and system performance metrics. Updates automatically every 2 seconds.</p>
            {dashError && <p className="error">{dashError}</p>}

            <div className="metric-grid">
              {metricCards.map((m) => (
                <div className="metric" key={m.label}>
                  <span>{m.label}</span>
                  <strong>{m.value}</strong>
                </div>
              ))}
            </div>

            <div className="metric-grid compact">
              <div className="metric">
                <span>Active Servers</span>
                <strong>
                  {activeServers}/{dash.servers.length}
                </strong>
              </div>
              <div className="metric">
                <span>Snapshot Time</span>
                <strong>{dash.generated_at || "-"}</strong>
              </div>
            </div>

            <h3>Backend Server Status</h3>
            <table>
              <thead>
                <tr>
                  <th>Server</th>
                  <th>Endpoint</th>
                  <th>Status</th>
                  <th>Load</th>
                  <th>Heartbeat (s)</th>
                </tr>
              </thead>
              <tbody>
                {dash.servers.map((server) => (
                  <tr key={server.server_id}>
                    <td>{server.server_id}</td>
                    <td>
                      {server.host}:{server.port}
                    </td>
                    <td>
                      <span className={server.healthy ? "tag up" : "tag down"}>
                        {server.healthy ? "Healthy" : "Down"}
                      </span>
                    </td>
                    <td>{server.load}</td>
                    <td>{server.last_heartbeat_sec}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="card">
            <h2>Traffic Analytics</h2>
            <p className="muted">Detailed analysis of request distribution patterns, server load, and recent transaction events.</p>

            <div className="bars">
              {Object.entries(dash.metrics?.action_counts || {}).map(([action, count]) => {
                const total = dash.metrics?.total_requests || 1;
                const pct = Math.round((count / total) * 100);
                return (
                  <div className="bar-row" key={action}>
                    <span>{action}</span>
                    <div className="bar-track">
                      <div className="bar-fill" style={{ width: `${pct}%` }} />
                    </div>
                    <strong>{count}</strong>
                  </div>
                );
              })}
            </div>

            <h3>Recent Events</h3>
            <div className="event-list">
              {(dash.metrics?.recent_events || []).map((event, idx) => (
                <div className="event" key={`${event.timestamp}-${idx}`}>
                  <span>{event.timestamp}</span>
                  <span>{event.action}</span>
                  <span>Server {event.server_id}</span>
                  <span className={event.status === "ok" ? "ok" : "fail"}>{event.status}</span>
                  <span>{event.latency_ms} ms</span>
                </div>
              ))}
            </div>
          </div>
        </section>
      )}

    </div>
  );
}

export default App;
