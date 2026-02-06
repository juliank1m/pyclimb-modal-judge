import hashlib
import hmac
import json
import os
import time

import modal

app = modal.App("pyclimb-judge")

api_image = modal.Image.debian_slim().pip_install("fastapi[standard]")
sandbox_image = modal.Image.debian_slim().apt_install("python3", "coreutils")


def _verify_signature(ts: str, sig: str, raw_body: bytes, token: str) -> bool:
    if not ts or not sig:
        return False
    try:
        ts_int = int(ts)
    except ValueError:
        return False

    # 5-minute replay window
    if abs(int(time.time()) - ts_int) > 300:
        return False

    expected = "sha256=" + hmac.new(
        token.encode("utf-8"),
        ts.encode("utf-8") + b"." + raw_body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, sig)


@app.function(
    image=api_image,
    secrets=[modal.Secret.from_name("pyclimb-judge")],
    timeout=60,
)
@modal.asgi_app(label="pyclimb-judge-api")
def web():
    from fastapi import FastAPI, HTTPException, Request

    api = FastAPI()

    @api.post("/execute")
    async def execute(req: Request):
        raw = await req.body()
        token = os.environ["JUDGE_TOKEN"]

        ts = req.headers.get("X-PyClimb-Timestamp", "")
        sig = req.headers.get("X-PyClimb-Signature", "")
        if not _verify_signature(ts, sig, raw, token):
            raise HTTPException(status_code=401, detail="invalid signature")

        try:
            body = json.loads(raw.decode("utf-8"))
        except Exception:
            raise HTTPException(status_code=400, detail="invalid json")

        mode = body.get("mode")
        code = body.get("code", "")
        timeout_s = int(body.get("timeout", 5))
        timeout_s = max(1, min(timeout_s, 10))  # clamp to 1..10s

        sb = modal.Sandbox.create(
            image=sandbox_image,
            timeout=timeout_s + 8,
            block_network=True,
            cpu=0.5,
            memory=256,  # MiB
        )

        try:
            if mode == "stdin":
                stdin_input = body.get("stdin_input", "")
                with sb.open("/tmp/code.py", "w") as f:
                    f.write(code)
                with sb.open("/tmp/input.txt", "w") as f:
                    f.write(stdin_input)
                cmd = f"cd /tmp && timeout {timeout_s} python3 code.py < input.txt"

            elif mode == "function":
                harness_code = body.get("harness_code", "")
                args_json = body.get("args_json", "")
                with sb.open("/tmp/submission.py", "w") as f:
                    f.write(code)
                with sb.open("/tmp/runner.py", "w") as f:
                    f.write(harness_code)
                with sb.open("/tmp/input.json", "w") as f:
                    f.write(args_json)
                cmd = f"cd /tmp && timeout {timeout_s} python3 runner.py"

            else:
                raise HTTPException(status_code=400, detail="invalid mode")

            p = sb.exec("bash", "-lc", cmd, timeout=timeout_s + 3)
            exit_code = p.wait()
            stdout = p.stdout.read()
            stderr = p.stderr.read()

            return {
                "stdout": (stdout or "")[:65536],
                "stderr": (stderr or "")[:65536],
                "exit_code": int(exit_code),
                "timed_out": int(exit_code) == 124,
                "error": None,
            }
        except Exception as e:
            return {
                "stdout": "",
                "stderr": "",
                "exit_code": -1,
                "timed_out": False,
                "error": f"judge internal error: {e}",
            }
        finally:
            sb.terminate()

    return api
