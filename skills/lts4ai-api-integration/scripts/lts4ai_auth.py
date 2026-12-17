"""LTS4AI desktop sign-in. Only the CLI exchanges a one-time authorization code."""
from __future__ import annotations

import base64
import hashlib
import hmac
import http.server
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

ORIGIN = "https://api.lts4ai.com"
SERVICE = "LTS4AI/Skill/api.lts4ai.com/v1"
ACCOUNT = "current"
TAG = re.compile(r"[A-Za-z0-9_-]{43}")
HELP = "尚未连接。请由助手运行 auth login 打开连接页，或在本机输入已有 Key。不要在聊天中发送密钥。"


class DenyRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _windows(op, value=None, target=SERVICE):
    import ctypes as c
    from ctypes import wintypes as w

    class Credential(c.Structure):
        _fields_ = [("Flags", w.DWORD), ("Type", w.DWORD), ("TargetName", w.LPWSTR),
                    ("Comment", w.LPWSTR), ("LastWritten", w.FILETIME),
                    ("CredentialBlobSize", w.DWORD), ("CredentialBlob", c.POINTER(c.c_ubyte)),
                    ("Persist", w.DWORD), ("AttributeCount", w.DWORD), ("Attributes", c.c_void_p),
                    ("TargetAlias", w.LPWSTR), ("UserName", w.LPWSTR)]

    lib = c.WinDLL("Advapi32.dll", use_last_error=True)
    pc = c.POINTER(Credential)
    lib.CredReadW.argtypes = (w.LPCWSTR, w.DWORD, w.DWORD, c.POINTER(pc))
    lib.CredWriteW.argtypes = (pc, w.DWORD)
    lib.CredDeleteW.argtypes = (w.LPCWSTR, w.DWORD, w.DWORD)
    lib.CredFree.argtypes = (c.c_void_p,)
    lib.CredFree.restype = None
    if op == "write":
        raw = value.encode("utf-8")
        blob = (c.c_ubyte * len(raw)).from_buffer_copy(raw)
        cred = Credential(Type=1, TargetName=target, UserName=ACCOUNT, Persist=2,
                          CredentialBlobSize=len(raw), CredentialBlob=blob)
        try:
            if lib.CredWriteW(c.byref(cred), 0):
                return True
        finally:
            c.memset(blob, 0, len(raw))
    elif op == "read":
        p = pc()
        if lib.CredReadW(target, 1, 0, c.byref(p)):
            try:
                return c.string_at(p.contents.CredentialBlob, p.contents.CredentialBlobSize).decode("utf-8")
            finally:
                lib.CredFree(p)
    elif op == "delete":
        if lib.CredDeleteW(target, 1, 0):
            return True
    else:
        raise ValueError("无效凭据操作")
    if c.get_last_error() == 1168 and op != "write":
        return None
    raise OSError("无法使用 Windows 凭据管理器")


def vault(op, value=None):
    if os.name == "nt":
        return _windows(op, value)
    if sys.platform == "darwin":
        try:
            from keyring.backends.macOS import Keyring
        except ImportError:
            if op == "read":
                return None
            raise OSError("无法连接钥匙串") from None
        store = Keyring()
        if op == "read":
            return store.get_password(SERVICE, ACCOUNT)
        if op == "write":
            store.set_password(SERVICE, ACCOUNT, value)
        elif op == "delete" and store.get_password(SERVICE, ACCOUNT):
            store.delete_password(SERVICE, ACCOUNT)
        return True
    tool = shutil.which("secret-tool")
    if tool and os.environ.get("DBUS_SESSION_BUS_ADDRESS"):
        mode = {"read": ["lookup"], "write": ["store", "--label=LTS4AI Skill"], "delete": ["clear"]}[op]
        p = subprocess.run([tool, *mode, "service", SERVICE, "account", ACCOUNT],
                           input=(value or "").encode(), capture_output=True, timeout=12)
        if op == "read":
            return p.stdout.decode().strip() if p.returncode == 0 else None
        if p.returncode == 0:
            return True
    if op == "read":
        return None
    raise OSError("未启用系统安全凭据存储")


def read_key(origin):
    # A legacy explicit key is still supported. A locally saved key is never sent to another origin.
    if origin == ORIGIN:
        try:
            saved = vault("read")
            if saved:
                return saved
        except (OSError, subprocess.SubprocessError, UnicodeError):
            pass
    return os.environ.get("LTS4AI_API_KEY", "").strip() or None


def json_request(path, data=None, key=None):
    headers = {"Accept": "application/json", "User-Agent": "LTS4AI-Skill/2"}
    body = None
    if data is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(data, ensure_ascii=False).encode()
    if key:
        headers["Authorization"] = "Bearer " + key
    req = urllib.request.Request(ORIGIN + path, data=body, headers=headers)
    with urllib.request.build_opener(DenyRedirect()).open(req, timeout=22) as r:
        return json.load(r)


def normalize(value):
    if not isinstance(value, str):
        raise ValueError("请检查 API Key")
    value = value.strip().removeprefix("Bearer ").strip().removeprefix("sk-")
    if not re.fullmatch(r"[A-Za-z0-9_-]{20,128}", value):
        raise ValueError("请粘贴完整的 LTS4AI API Key")
    return "sk-" + value


def validate(key, model=None):
    data = json_request("/v1/models", key=key)
    if not isinstance(data, dict) or not isinstance(data.get("data"), list):
        raise ValueError("模型目录响应异常，请稍后再试")
    ids = {v["id"] for v in data["data"] if isinstance(v, dict) and isinstance(v.get("id"), str)}
    if not ids or model and model not in ids:
        raise ValueError("此 Key 无法使用所选模型，请换一把或在控制台创建专用 Key")
    return len(ids)


class Loopback(http.server.HTTPServer):
    allow_reuse_address = False

    def get_request(self):
        sock, addr = super().get_request()
        sock.settimeout(4)
        return sock, addr

    def handle_error(self, *args):
        pass


class LocalPage(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_data(self, status, obj):
        html = isinstance(obj, str)
        data = obj.encode("utf-8") if html else json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", ("text/html" if html else "application/json") + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; "
                         "script-src 'nonce-" + self.server.nonce + "'; connect-src 'self'; "
                         "frame-ancestors 'none'; form-action 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers.get("Host") != self.server.host or self.path not in ("/", "/finish"):
            return self.send_data(404, {})
        page = Path(__file__).with_name("connect.html").read_text(encoding="utf-8")
        self.send_data(200, page.replace("__NONCE__", self.server.nonce))

    def do_POST(self):
        app = self.server
        if (self.path != "/connect" or self.headers.get("Host") != app.host or
                self.headers.get("Origin") != "http://" + app.host or
                self.headers.get("Content-Type") != "application/json" or
                self.headers.get("Transfer-Encoding") or len(self.headers.get_all("Content-Length", [])) != 1):
            return self.send_data(403, {})
        try:
            size = int(self.headers["Content-Length"])
            if not 1 <= size <= 2048:
                return self.send_data(413, {})
            msg = json.loads(self.rfile.read(size))
            if (not isinstance(msg, dict) or not isinstance(msg.get("state"), str)
                    or not hmac.compare_digest(msg["state"].encode(), app.state.encode())
                    or app.done or time.monotonic() > app.deadline):
                return self.send_data(403, {})
            op = msg.get("action")
            if op == "cancel":
                app.done = True
                return self.send_data(200, {"cancelled": True})
            if op == "start":
                if not app.ticket:
                    result = json_request("/skill-connect/start", {
                        "port": app.server_port, "state": app.state, "model": app.model or "",
                        "challenge": base64.urlsafe_b64encode(hashlib.sha256(app.verifier.encode()).digest()).decode().rstrip("=")})
                    ticket = result.get("ticket")
                    if not isinstance(ticket, str) or not TAG.fullmatch(ticket):
                        raise OSError("Invalid connection")
                    app.ticket = ticket
                return self.send_data(200, {"url": ORIGIN + "/skill-connect/#" + app.ticket})
            if op == "finish" and app.ticket and isinstance(msg.get("code"), str) and TAG.fullmatch(msg["code"]):
                result = json_request("/skill-connect/exchange", {"ticket": app.ticket,
                                      "code": msg["code"], "verifier": app.verifier})
                key = normalize(result.get("key"))
            elif op == "paste":
                key = normalize(msg.get("key"))
            else:
                return self.send_data(400, {})
            count = validate(key, app.model)
            try:
                vault("write", key)
                if vault("read") != key:
                    raise OSError("保存失败")
                app.saved = True
            except Exception:
                if not app.session_ok:
                    return self.send_data(409, {"message": "本机系统凭据库无法保存。请启用系统凭据库或让助手为当前任务连接。"})
            app.key, app.count, app.done = key, count, True
            return self.send_data(200, {"connected": True, "saved": app.saved, "count": count})
        except urllib.error.HTTPError as exc:
            message = "Key 无效或无权限，请检查后重试。" if exc.code in (401, 403) else "授权已过期或暂不可用，请重新连接。"
            app.ticket = None
        except ValueError as exc:
            message = str(exc) if str(exc).startswith(("请粘贴", "此 Key", "模型目录响应")) else "连接信息无效，请重试。"
            app.ticket = None
        except Exception:
            message = "连接超时或网络不可用，请重试。已创建的 Key 可从控制台再次选择。"
            app.ticket = None
        self.send_data(400, {"message": message})


def connect(model=None, *, paste=False, timeout=300, session_ok=False, opener=None):
    if model and (len(model) > 128 or re.search(r"[\x00-\x1f\x7f]", model)):
        raise ValueError("请检查模型名")
    if not 15 <= timeout <= 900:
        raise ValueError("连接等待时间须在 15 到 900 秒内")
    with Loopback(("127.0.0.1", 0), LocalPage) as app:
        app.host = "127.0.0.1:" + str(app.server_port)
        app.state, app.nonce, app.verifier = (secrets.token_urlsafe(32) for _ in range(3))
        app.model, app.ticket, app.session_ok = model, None, session_ok
        app.key, app.done, app.saved, app.count = None, False, False, 0
        app.deadline, app.timeout = time.monotonic() + timeout, .4
        url = "http://" + app.host + "/#" + app.state + ("&paste" if paste else "")
        if not (opener or webbrowser.open)(url):
            raise ValueError("未能打开本机浏览器。请在有浏览器的本机使用连接功能。")
        print("已打开本机连接页。完成授权后会自动继续，无需回复或重启。", file=sys.stderr, flush=True)
        while not app.done and time.monotonic() < app.deadline:
            app.handle_request()
        if not app.key:
            raise ValueError("连接已取消或超时。未发送生成请求。")
        return app.key, app.count, app.saved


def register(commands):
    auth = commands.add_parser("auth", help="浏览器连接、检查或移除本机连接")
    cmd = auth.add_subparsers(dest="action", required=True)
    login = cmd.add_parser("login", help="打开官方授权或本机安全输入页")
    login.add_argument("--model")
    login.add_argument("--paste", action="store_true", help="在本机页面直接输入已有 Key")
    login.add_argument("--timeout", type=int, default=300)
    cmd.add_parser("status").add_argument("--model")
    cmd.add_parser("logout")


def run(args, origin):
    if origin != ORIGIN:
        raise ValueError("连接管理仅用于 LTS4AI 正式站，未使用本机凭据")
    if args.action == "logout":
        vault("delete")
        print(json.dumps({"removed_local": True, "environment_configured": bool(os.environ.get("LTS4AI_API_KEY"))}))
        return 0
    if args.action == "login":
        _, n, saved = connect(args.model, paste=args.paste, timeout=args.timeout)
        result = {"connected": True, "model_count": n, "saved": saved, "generation_sent": False}
    else:
        key = read_key(origin)
        if not key:
            print(json.dumps({"connected": False, "reason": "login_required"}))
            return 2
        result = {"connected": True, "model_count": validate(key, args.model), "generation_sent": False}
    print(json.dumps(result))
    return 0
