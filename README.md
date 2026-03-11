# Intelligent Load Balancer Project (Full Web UI)

This project is now fully web UI based:
- React Student Portal
- React Admin Dashboard
- React Architecture/Presentation screen
- Python API + Python load balancer + Python backend servers

## Architecture
React (`frontend-react`) -> Python API (`api_server.py`) -> Load Balancer (`load_balancer.py`) -> Backend Servers (`server1.py`, `server2.py`, `server3.py`)

## Smart features demonstrated
- Least-load request routing
- Heartbeat-based health monitoring
- Automatic failover if any server goes down
- Live dashboard metrics and event stream
- Per-server concurrency cap (`MAX_SERVER_LOAD`) to demonstrate overload rejection

## Start backend stack
From `d:\CN`:

```powershell
.\start_demo.ps1
```

If blocked by policy:

```powershell
powershell -ExecutionPolicy Bypass -File .\start_demo.ps1
```

Optional: set per-server max concurrent load before starting backend:

```powershell
$env:MAX_SERVER_LOAD="2"
.\start_demo.ps1
```

## Start React app
In new terminal:

```powershell
cd d:\CN\frontend-react
npm install
npm run dev
```

Open in browser:
- `http://127.0.0.1:5173`

## Views in React app
1. Student Portal
- Login
- Exam Form Submission
- Result Fetch with Result Card

2. Admin Dashboard
- Active server count
- Total requests
- Success rate
- Average latency
- Per-server health/load table
- Action distribution bars
- Recent events feed

3. Architecture
- Ready-to-present step flow for teacher/viva

## API endpoints
- `POST /api/login`
- `POST /api/exam-form`
- `POST /api/result`
- `GET /api/health`
- `GET /api/dashboard/servers`
- `GET /api/dashboard/metrics`
- `GET /api/dashboard/overview`

## Viva demo script
1. Open Student Portal and send Login/Exam Form/Result requests.
2. Open Admin Dashboard and show metrics updating live.
3. Stop one server terminal (for example Server 2).
4. Send new requests again.
5. Show failover: requests still succeed and dashboard marks server down.

## Overload test (force 503 responses)
1. Keep only one backend server running (stop Server 2 and Server 3).
2. Use low cap: `MAX_SERVER_LOAD=2`.
3. Run burst test:

```powershell
python stress_test.py --requests 20
```

Expected: some requests succeed, many fail with `503` and message `All healthy servers are overloaded. Please retry shortly.`
