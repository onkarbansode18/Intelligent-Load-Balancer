import argparse
import json
import threading
import time
import urllib.error
import urllib.request


def send_result(api_base: str, roll_prefix: str, idx: int, timeout: int) -> dict:
    payload = {"roll_no": f"{roll_prefix}{idx:03d}", "semester": "5"}
    req = urllib.request.Request(
        f"{api_base}/result",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    start = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            return {
                "ok": resp.status == 200 and body.get("status") == "ok",
                "status": resp.status,
                "server_id": body.get("server_id"),
                "message": body.get("message"),
                "elapsed_ms": int((time.time() - start) * 1000),
            }
    except urllib.error.HTTPError as exc:
        try:
            body = json.loads(exc.read().decode("utf-8"))
            msg = body.get("message", str(exc))
        except Exception:
            msg = str(exc)
        return {
            "ok": False,
            "status": exc.code,
            "server_id": None,
            "message": msg,
            "elapsed_ms": int((time.time() - start) * 1000),
        }
    except Exception as exc:
        return {
            "ok": False,
            "status": 0,
            "server_id": None,
            "message": str(exc),
            "elapsed_ms": int((time.time() - start) * 1000),
        }


def main() -> None:
    parser = argparse.ArgumentParser(description="Burst test for result endpoint")
    parser.add_argument("--api-base", default="http://127.0.0.1:8000/api")
    parser.add_argument("--requests", type=int, default=20)
    parser.add_argument("--timeout", type=int, default=12)
    parser.add_argument("--roll-prefix", default="CS")
    args = parser.parse_args()

    results = [None] * args.requests

    def worker(i: int) -> None:
        results[i] = send_result(args.api_base, args.roll_prefix, i + 1, args.timeout)

    threads = [threading.Thread(target=worker, args=(i,), daemon=True) for i in range(args.requests)]

    t0 = time.time()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    total_ms = int((time.time() - t0) * 1000)

    ok = sum(1 for r in results if r and r["ok"])
    fail = args.requests - ok

    print(f"Total requests: {args.requests}")
    print(f"Success: {ok}")
    print(f"Failed: {fail}")
    print(f"Wall time: {total_ms} ms")

    server_hits = {}
    for r in results:
        sid = r.get("server_id") if r else None
        if sid:
            server_hits[sid] = server_hits.get(sid, 0) + 1
    print(f"Server hits: {server_hits}")

    if fail:
        print("\nFailure samples:")
        for r in results:
            if not r["ok"]:
                print(f"  status={r['status']} message={r['message']} elapsed={r['elapsed_ms']}ms")


if __name__ == "__main__":
    main()
