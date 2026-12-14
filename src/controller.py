#!/usr/bin/python3
"""MacDPI TR supervisor. Standard library only; original wrapper, SpoofDPI engine."""
import argparse
import contextlib
import ctypes
import fcntl
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import signal
import socket
import socketserver
import ssl
import stat
import struct
import subprocess
import sys
import threading
import time
import urllib.request
import localization
from localization import translate, output

HERE = Path(__file__).resolve().parent
ENGINE = HERE / "spoofdpi"
ENGINE_HASH = "66548b43dce24011b58c52b9e297d462359c9f30d1e3f11f1a0e251fd0da6cbe"
STATE = Path("/var/db/macdpi-tr")
STATE_OWNER_UID = 0
PROFILES = {
    "standard": ("Dengeli", "chunk:8", ["https://1.1.1.1/dns-query", "https://8.8.8.8/dns-query"]),
    "strong": ("Önerilen (1 bayt)", "chunk:1", ["https://8.8.8.8/dns-query", "https://1.1.1.1/dns-query"]),
    "sni": ("Alternatif SNI", "sni", ["https://8.8.8.8/dns-query", "https://1.1.1.1/dns-query"]),
}
stopping = threading.Event()
auto_reconnect = threading.Event()
reconnect_settings_changed = threading.Event()
runtime_status = {}
PRIVILEGE_REQUIRED = 77
ACTIVE_PHASES = {"starting", "connected", "reconnecting", "stopping", "repairing"}

class ConnectionInterrupted(RuntimeError):
    """A recoverable interruption after cleanup, not a configuration error."""

def parse_network_signature(text):
    networks = []
    for block in re.findall(r"<dictionary>\s*\{([^{}]*)\}", text):
        fields = dict(re.findall(r"^\s*(PrimaryInterface|PrimaryService|Router)\s*:\s*(\S+)\s*$", block, re.M))
        if fields.get("PrimaryInterface"):
            networks.append(tuple(fields.get(key, "") for key in ("PrimaryInterface", "PrimaryService", "Router")))
    return tuple(sorted(set(networks)))

def network_signature():
    proc = subprocess.run(["/usr/sbin/scutil"],
        input="show State:/Network/Global/IPv4\nshow State:/Network/Global/IPv6\nquit\n",
        capture_output=True, text=True, timeout=3)
    if proc.returncode:
        raise RuntimeError("Ağ durumu okunamadı.")
    networks = parse_network_signature(proc.stdout)
    if not networks:
        return None
    addresses = []
    for iface in sorted({item[0] for item in networks}):
        text = run("/sbin/ifconfig", iface, timeout=3)
        addresses.extend((iface, ip) for ip in re.findall(r"^\s*inet\s+(\S+)", text, re.M))
    return networks, tuple(sorted(addresses))

def dns_reachable(port=53):
    # Check the actual local DNS->DoH->TUN path. A single failure is tolerated;
    # never equate an individual blocked website with a broken connection.
    ident = os.urandom(2)
    query = ident + b"\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00\x07example\x03com\x00\x00\x01\x00\x01"
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(3)
            sock.sendto(query, ("127.0.0.1", port))
            reply, peer = sock.recvfrom(4096)
        return (peer == ("127.0.0.1", port) and len(reply) >= 12 and reply[:2] == ident
                and bool(reply[2] & 0x80) and reply[3] & 15 == 0 and int.from_bytes(reply[6:8], "big") > 0)
    except OSError:
        return False

class HealthState:
    def __init__(self, signature):
        self.original = signature
        self.reset()
    def reset(self):
        self.network_failures = 0
        self.dns_failures = 0
    def observe(self, signature, reachable):
        self.network_failures = self.network_failures + 1 if signature != self.original or signature is None else 0
        self.dns_failures = 0 if reachable else self.dns_failures + 1
        if self.network_failures >= 2:
            return "Ağ bağlantısı değişti veya kesildi."
        if self.dns_failures >= 3:
            return "Bağlantı kontrolleri art arda başarısız oldu."
        return None

class HealthMonitor:
    def __init__(self, signature):
        self.health = HealthState(signature)
        self.closed = threading.Event()
        self.interrupted = threading.Event()
        self.reason = ""
        self.thread = threading.Thread(target=self.loop, daemon=True)
        self.lock = threading.Lock()
    def reset(self):
        with self.lock:
            self.health.reset()
            self.interrupted.clear()
    def start(self):
        self.thread.start()
    def loop(self):
        while not self.closed.wait(5):
            if not auto_reconnect.is_set():
                self.reset()
                continue
            try:
                signature = network_signature()
                reachable = dns_reachable() if signature == self.health.original else False
            except (OSError, RuntimeError, subprocess.TimeoutExpired):
                signature, reachable = None, False
            if self.closed.is_set() or not auto_reconnect.is_set():
                continue
            with self.lock:
                reason = self.health.observe(signature, reachable)
                if reason:
                    self.reason = reason
                    self.interrupted.set()
    def close(self):
        self.closed.set()
        deadline = time.monotonic() + 15
        while self.thread.is_alive() and time.monotonic() < deadline:
            self.thread.join(timeout=0.2)
            heartbeat()

def retry_delay(attempt):
    return min(2 ** min(max(attempt, 1), 5), 30)

def wait_for_retry(attempt):
    delay = retry_delay(attempt)
    deadline = time.monotonic() + delay
    publish_status("reconnecting", retry_attempt=attempt, retry_at=time.time() + delay)
    while not stopping.is_set() and auto_reconnect.is_set():
        if time.monotonic() >= deadline:
            return True
        heartbeat()
        stopping.wait(min(0.25, max(0, deadline - time.monotonic())))
    return False

def supervise(profile):
    attempt = 0
    connected_once = False
    while not stopping.is_set():
        try:
            serve(profile)
            return
        except ConnectionInterrupted as error:
            if stopping.is_set():
                return
            connected_at = runtime_status.get("connected_at")
            connected_once = connected_once or connected_at is not None
            # Do not retry a failed initial engine setup, or any attempt whose
            # DNS/route cleanup failed. Never overwrite an unresolved backup.
            if (not auto_reconnect.is_set() or stopping.is_set() or
                    (STATE / "backup.json").exists() or not connected_once):
                raise
            if connected_at is not None and time.monotonic() - connected_at >= 60:
                attempt = 0
            runtime_status.pop("connected_at", None)
            attempt += 1
            publish_status("reconnecting", message=str(error))
            if not wait_for_retry(attempt):
                return
            publish_status("starting", message="", retry_at=None)

def run(*args, timeout=15):
    p = subprocess.run(args, capture_output=True, text=True, timeout=timeout, env={**os.environ, "LC_ALL": "C"})
    out = p.stdout.strip()
    if p.returncode or out.startswith("** Error") or "AuthorizationCreate() failed" in out:
        raise RuntimeError(" ".join(args[:2]) + ": " + (p.stderr.strip() or out))
    return out

def atomic_json(path, data, mode=0o600):
    tmp = path.with_suffix(".tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, mode)
    with os.fdopen(fd, "w") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.chmod(tmp, mode)
    os.replace(tmp, path)

def fingerprint(pid):
    try:
        return run("/bin/ps", "-ww", "-p", str(pid), "-o", "lstart=", "-o", "command=")
    except (RuntimeError, subprocess.TimeoutExpired):
        return ""

def matches(pid, fp):
    return bool(pid and fp and fingerprint(pid) == fp)

def ensure_state_directory():
    STATE.mkdir(mode=0o755, parents=False, exist_ok=True)
    s = STATE.lstat()
    if not stat.S_ISDIR(s.st_mode) or s.st_uid != STATE_OWNER_UID or s.st_mode & 0o022:
        raise RuntimeError("Durum klasörünün sahibi veya izinleri geçersiz: " + str(STATE))
    # mkdir's requested mode is masked by umask(077). The old release therefore
    # created 0700 and hid even its 0644 status file from the unprivileged UI.
    # Only public status is readable; backup and logs remain 0600.
    os.chmod(STATE, 0o755)

def prepare_state():
    ensure_state_directory()
    fd = os.open(str(STATE / "lock"), os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(fd)
        raise RuntimeError("MacDPI TR zaten çalışıyor. Önce Durdur düğmesini kullan.")
    return fd

def read_state():
    p = STATE / "backup.json"
    return json.loads(p.read_text()) if p.exists() else None

def dns_servers(service):
    out = run("/usr/sbin/networksetup", "-getdnsservers", service)
    if "There aren't any DNS Servers set" in out:
        return []
    result = out.splitlines()
    if not result:
        raise RuntimeError("DNS ayarları okunamadı.")
    for value in result:
        ipaddress.ip_address(value.split("%")[0])
    return result

def set_dns(service, values):
    run("/usr/sbin/networksetup", "-setdnsservers", service, *(values or ["Empty"]))
    if dns_servers(service) != values:
        raise RuntimeError("DNS ayarı doğrulanamadı: " + service)

def route_interface():
    out = run("/sbin/route", "-n", "get", "1.1.1.1")
    m = re.search(r"^\s*interface:\s*(\S+)", out, re.M)
    if not m:
        raise RuntimeError("İnternet bağlantısının arayüzü bulunamadı.")
    return m.group(1)

def active_service():
    iface = route_interface()
    if iface.startswith("utun"):
        raise RuntimeError("Bir VPN/TUN bağlantısı açık. Önce onu kapatıp yeniden dene.")
    order = run("/usr/sbin/networksetup", "-listnetworkserviceorder")
    last = None
    for line in order.splitlines():
        m = re.match(r"\((\d+)\) (.+)", line)
        if m:
            last = m.group(2).strip()
        if last and re.search(r"Device:\s*" + re.escape(iface) + r"\)", line):
            return last
    raise RuntimeError("Aktif ağ servisi bulunamadı: " + iface)

def verify_engine():
    if hashlib.sha256(ENGINE.read_bytes()).hexdigest() != ENGINE_HASH:
        raise RuntimeError("SpoofDPI dosyasının SHA-256 değeri doğrulanamadı.")

def engine_args(profile, mode="tun", port=None):
    split = PROFILES[profile][1]
    args = [str(ENGINE), "serve", "--clean", "--no-tui", "--app-mode", mode,
            "--desync-tls-split-mode", split, "--tcp-timeout", "15000"]
    if mode == "tun":
        args += ["--auto-configure-network", "--desync-udp-fake-preflight", "4",
                 "--desync-quic-fake-preflight", "4", "--desync-quic-mode", "fake"]
    else:
        args += ["--listen-addr", "127.0.0.1:" + str(port), "--dns-mode", "https",
                 "--dns-https-url", PROFILES[profile][2][0]]
    return args

class DNSBridge:
    def __init__(self, endpoints, port=53):
        self.endpoints = endpoints
        self.gate = threading.BoundedSemaphore(32)
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),
            urllib.request.HTTPSHandler(context=ssl.create_default_context()))
        bridge = self
        class UDP(socketserver.BaseRequestHandler):
            def handle(self):
                data, sock = self.request
                answer = bridge.answer(data)
                if answer:
                    sock.sendto(answer, self.client_address)
        class TCP(socketserver.BaseRequestHandler):
            def handle(self):
                self.request.settimeout(10)
                while True:
                    header = recv_exact(self.request, 2)
                    if not header:
                        return
                    size = struct.unpack("!H", header)[0]
                    if size < 12 or size > 4096:
                        return
                    body = recv_exact(self.request, size)
                    if not body:
                        return
                    answer = bridge.answer(body)
                    if not answer:
                        return
                    self.request.sendall(struct.pack("!H", len(answer)) + answer)
        class UDPS(socketserver.ThreadingUDPServer):
            daemon_threads = True
            max_packet_size = 4096
        class TCPS(socketserver.ThreadingTCPServer):
            daemon_threads = True
            allow_reuse_address = True  # Rebind after reconnect/TCP TIME_WAIT.
        self.udp = UDPS(("127.0.0.1", port), UDP)
        try:
            self.tcp = TCPS(("127.0.0.1", port), TCP)
        except Exception:
            self.udp.server_close()
            raise
    def answer(self, query):
        if len(query) < 12 or len(query) > 4096 or not self.gate.acquire(False):
            return None
        try:
            for endpoint in self.endpoints:
                try:
                    req = urllib.request.Request(endpoint, query,
                        {"Content-Type": "application/dns-message", "Accept": "application/dns-message"})
                    with self.opener.open(req, timeout=5) as r:
                        answer = r.read(65536)
                    if 12 <= len(answer) <= 65535 and answer[:2] == query[:2] and answer[2] & 0x80:
                        return answer
                except Exception:
                    continue
            # SERVFAIL while preserving the question and transaction ID.
            return query[:2] + bytes([(query[2] | 0x80) & 0xFB, (query[3] & 0xF0) | 2]) + query[4:6] + b"\x00" * 6 + query[12:]
        finally:
            self.gate.release()
    def start(self):
        for server in (self.udp, self.tcp):
            threading.Thread(target=server.serve_forever, daemon=True).start()
    def close(self):
        for server in (self.udp, self.tcp):
            server.shutdown()
            server.server_close()

def recv_exact(sock, size):
    out = b""
    while len(out) < size:
        data = sock.recv(size - len(out))
        if not data:
            return None
        out += data
    return out

def stop_owned_engine(state):
    pid, fp = state.get("engine_pid"), state.get("engine_fp")
    if matches(pid, fp):
        os.kill(pid, signal.SIGTERM)
        end = time.monotonic() + 15
        while matches(pid, fp) and time.monotonic() < end:
            heartbeat()
            # A child may be waiting to be reaped.
            with contextlib.suppress(ChildProcessError):
                result, _ = os.waitpid(pid, os.WNOHANG)
                if result:
                    break
            time.sleep(0.1)
        if matches(pid, fp):
            raise RuntimeError("TUN motoru kapanmadı. Onar komutunu tekrar çalıştır.")

def restore_dns(state):
    if state.get("dns_changed"):
        current = dns_servers(state["service"])
        if current == ["127.0.0.1"]:
            set_dns(state["service"], state["dns"])
        elif current != state["dns"]:
            output("DNS ayarı başka bir uygulama tarafından değiştirilmiş; yeni ayar korundu.", flush=True)

def clear_state():
    (STATE / "backup.json").unlink(missing_ok=True)

def publish_status(phase, **fields):
    runtime_status.update({key: translate(value) if key in ("message", "profile") else value for key, value in fields.items()})
    runtime_status.update(schema=2, state=phase, pid=os.getpid(), updated_at=time.time(),
                          auto_reconnect=auto_reconnect.is_set(), capabilities=["auto_reconnect"])
    atomic_json(STATE / "status.json", runtime_status, 0o644)

def heartbeat():
    if runtime_status and time.time() - runtime_status.get("updated_at", 0) > 0.8:
        publish_status(runtime_status["state"])

def process_alive(pid):
    try:
        os.kill(int(pid), 0)
        return True
    except PermissionError:
        return True  # The supervisor runs as root; the UI does not.
    except (ProcessLookupError, TypeError, ValueError):
        return False

def peer_uid(sock):
    uid, gid = ctypes.c_uint(), ctypes.c_uint()
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.getpeereid(sock.fileno(), ctypes.byref(uid), ctypes.byref(gid)) != 0:
        raise PermissionError("Yerel istemci kimliği doğrulanamadı.")
    return uid.value

def read_logs():
    sections = []
    for name in ("engine.log", "supervisor.log"):
        path = STATE / name
        if path.exists():
            with path.open("rb") as f:
                f.seek(max(0, path.stat().st_size - 32768))
                sections.append(name + "\n" + f.read(32768).decode("utf-8", errors="replace"))
    return "\n\n".join(sections) or "Henüz günlük oluşmadı."

class ControlServer:
    """Root-owned socket; stop/log requests are authorized by kernel peer UID."""
    def __init__(self, owner_uid):
        path = STATE / "control.sock"
        path.unlink(missing_ok=True)  # The global session lock is held here.
        self.owner_uid = owner_uid
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.bind(str(path))
        os.chmod(path, 0o666)
        self.sock.listen(4)
        self.sock.settimeout(0.25)
        self.closed = threading.Event()
        self.thread = threading.Thread(target=self.loop, daemon=True)
    def start(self):
        self.thread.start()
    def handle(self, conn):
        conn.settimeout(2)
        if peer_uid(conn) not in (0, self.owner_uid):
            return {"ok": False, "error": "Bu oturum başka bir kullanıcıya ait."}
        data = bytearray()
        while b"\n" not in data and len(data) <= 1024:
            part = conn.recv(1024 - len(data) + 1)
            if not part:
                break
            data.extend(part)
        if len(data) > 1024:
            return {"ok": False, "error": "İstek çok uzun."}
        request = json.loads(data.decode("utf-8"))
        if request.get("action") == "stop":
            stopping.set()
            return {"ok": True, "state": "stopping"}
        if request.get("action") == "logs":
            return {"ok": True, "log": read_logs()}
        if request.get("action") == "configure":
            enabled = request.get("auto_reconnect")
            if type(enabled) is not bool:
                return {"ok": False, "error": "Geçersiz yeniden bağlanma ayarı."}
            if enabled:
                auto_reconnect.set()
            else:
                auto_reconnect.clear()
            reconnect_settings_changed.set()
            return {"ok": True, "auto_reconnect": auto_reconnect.is_set()}
        return {"ok": False, "error": "Desteklenmeyen işlem."}
    def loop(self):
        while not self.closed.is_set():
            try:
                conn, _ = self.sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            with conn:
                try:
                    response = self.handle(conn)
                except Exception as e:
                    response = {"ok": False, "error": str(e)}
                with contextlib.suppress(OSError):
                    conn.sendall(json.dumps(response, ensure_ascii=False).encode("utf-8") + b"\n")
    def close(self):
        self.closed.set()
        self.thread.join(timeout=3)
        self.sock.close()
        (STATE / "control.sock").unlink(missing_ok=True)

def control_request(action, **fields):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.settimeout(4)
        sock.connect(str(STATE / "control.sock"))
        sock.sendall(json.dumps({"action": action, **fields}).encode("utf-8") + b"\n")
        data = bytearray()
        while len(data) < 262144:
            part = sock.recv(8192)
            if not part:
                break
            data.extend(part)
        answer = json.loads(data)
        if not answer.get("ok"):
            raise RuntimeError(answer.get("error", "İşlem başarısız."))
        return answer

def recover(state):
    if matches(state.get("pid"), state.get("fp")):
        raise RuntimeError("Oturum hâlâ açık. Önce Durdur seçeneğini kullan.")
    restore_dns(state)
    stop_owned_engine(state)
    # Starting in HTTP mode makes the official engine remove its tagged, dead
    # TUN leftovers. Never use a blanket route flush or reset DHCP settings.
    port = free_port()
    with (STATE / "recovery.log").open("wb") as log:
        proc = subprocess.Popen(engine_args("standard", "http", port), stdout=log, stderr=log)
        try:
            wait_port(proc, port)
        finally:
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=20)
    clear_state()
    output("Önceki DNS ayarları ve motorun ağ değişiklikleri geri yüklendi.", flush=True)

def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]

def wait_port(proc, port):
    end = time.monotonic() + 15
    while time.monotonic() < end:
        heartbeat()
        if proc.poll() is not None:
            raise RuntimeError("SpoofDPI başlatılamadı. Motor günlüğünü kontrol et.")
        with socket.socket() as s:
            s.settimeout(0.2)
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return
        time.sleep(0.1)
    raise RuntimeError("SpoofDPI yanıt vermiyor.")

def serve(profile):
    verify_engine()
    old = read_state()
    if old:
        recover(old)
    try:
        signature = network_signature()
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
        raise ConnectionInterrupted("Ağ durumu okunamadı.") from error
    if signature is None:
        raise ConnectionInterrupted("İnternet bağlantısı bekleniyor.")
    try:
        service = active_service()
    except RuntimeError as error:
        if "VPN/TUN" in str(error):
            raise
        raise ConnectionInterrupted("İnternet bağlantısı bekleniyor.") from error
    state = {"pid": os.getpid(), "fp": fingerprint(os.getpid()), "service": service,
             "dns": dns_servers(service), "dns_changed": False, "profile": profile}
    bridge = None
    proc = None
    monitor = None
    cleanup_ok = False
    before = set(run("/sbin/ifconfig", "-l").split())
    atomic_json(STATE / "backup.json", state)
    publish_status("starting", profile=PROFILES[profile][0], service=service)
    try:
        bridge = DNSBridge(PROFILES[profile][2])
        bridge.start()
        output("Başlatılıyor: " + PROFILES[profile][0] + " / " + service, flush=True)
        with (STATE / "engine.log").open("wb") as log:
            proc = subprocess.Popen(engine_args(profile), stdout=log, stderr=log)
            state.update(engine_pid=proc.pid, engine_fp=fingerprint(proc.pid))
            atomic_json(STATE / "backup.json", state)
            end = time.monotonic() + 20
            while time.monotonic() < end:
                heartbeat()
                if stopping.is_set():
                    return
                if proc.poll() is not None:
                    raise ConnectionInterrupted("TUN başlatılamadı. /var/db/macdpi-tr/engine.log dosyasını kontrol et.")
                current = set(run("/sbin/ifconfig", "-l").split()) - before
                if any(i.startswith("utun") for i in current) and route_interface() in current:
                    break
                time.sleep(0.2)
            else:
                raise ConnectionInterrupted("TUN rotası doğrulanamadı; bağlantı açılmadı.")
            state["dns_changed"] = True
            atomic_json(STATE / "backup.json", state)
            set_dns(service, ["127.0.0.1"])
            publish_status("connected", profile=PROFILES[profile][0], service=service, message="",
                           connected_at=time.monotonic(), retry_attempt=0, retry_at=None)
            monitor = HealthMonitor(signature)
            monitor.start()
            output("\nBAĞLANTI AÇIK — Discord/Roblox'u tamamen kapatıp yeniden aç.\n"
                  "Kapatmak için uygulamadaki Durdur düğmesi.\n"
                  "Bu bir VPN değildir; IP adresini gizlemez.\n", flush=True)
            while not stopping.wait(0.5):
                if reconnect_settings_changed.is_set():
                    reconnect_settings_changed.clear()
                    monitor.reset()
                if proc.poll() is not None:
                    raise ConnectionInterrupted("SpoofDPI beklenmedik biçimde kapandı.")
                if auto_reconnect.is_set() and monitor.interrupted.is_set():
                    raise ConnectionInterrupted(monitor.reason)
                publish_status("connected")
    finally:
        publish_status("stopping")
        if monitor:
            monitor.close()
        output("Ağ ayarları geri yükleniyor…", flush=True)
        errors = []
        try:
            restore_dns(state)
        except Exception as e:
            errors.append(str(e))
        try:
            stop_owned_engine(state)
            if proc:
                proc.wait(timeout=20)
        except Exception as e:
            errors.append(str(e))
        if bridge:
            bridge.close()
        if not errors:
            clear_state()
            cleanup_ok = True
            output("Bağlantı kapandı. Önceki DNS ayarların geri yüklendi.", flush=True)
        else:
            output("ONAR GEREKLİ: " + "; ".join(errors), flush=True)
        if not cleanup_ok:
            raise RuntimeError("Geri yükleme tamamlanamadı. Uygulamadaki Onar düğmesini kullan.")

def status():
    try:
        s = json.loads((STATE / "status.json").read_text())
        if s.get("schema") == 2:
            if s["state"] in ACTIVE_PHASES and (not process_alive(s.get("pid")) or time.time() - s.get("updated_at", 0) > 8):
                return {"schema": 2, "state": "recoveryRequired", "message": "Arka plan süreci yanıt vermiyor. Ağ ayarlarını onar."}
            return s
        if matches(s["pid"], s["fp"]):
            return {**s, "state": "connected", "legacy": True}
        return {"state": "recoveryRequired", "message": "Önceki oturum kapanmış; ağ ayarlarını onar."}
    except PermissionError:
        return {"state": "unknown", "requires_sync": True, "message": "Önceki sürümün durum klasörüne erişilemiyor. Durumu eşitle."}
    except FileNotFoundError:
        if (STATE / "backup.json").exists():
            return {"state": "recoveryRequired", "message": "Önceki oturumun ağ ayarları kontrol edilmeli."}
        return {"state": "stopped"}
    except (OSError, ValueError, KeyError):
        return {"state": "unknown", "message": "Bağlantı durumu okunamadı; durumu eşitle."}

def start_background(profile, owner_uid, reconnect=False):
    verify_engine()
    lock = prepare_state()
    try:
        with (STATE / "supervisor.log").open("wb") as log:
            proc = subprocess.Popen([sys.executable, str(HERE / "controller.py"), "run", "--profile", profile,
                "--owner-uid", str(owner_uid), "--language", localization.LANGUAGE, "--lock-fd", str(lock),
                "--auto-reconnect", "on" if reconnect else "off"], stdin=subprocess.DEVNULL,
                stdout=log, stderr=log, start_new_session=True, close_fds=True, pass_fds=(lock,))
        end = time.monotonic() + 4
        while time.monotonic() < end:
            value = status()
            if value.get("pid") == proc.pid and value.get("schema") == 2:
                return {"started": True, "pid": proc.pid}
            if proc.poll() is not None:
                raise RuntimeError(value.get("message") or "Arka plan süreci başlatılamadı. Günlüğü kontrol et.")
            time.sleep(0.05)
        raise RuntimeError("Arka plan sürecinden başlangıç yanıtı alınamadı.")
    finally:
        os.close(lock)

def wait_stopped(timeout=60):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        value = status()
        if value["state"] not in ACTIVE_PHASES:
            if value["state"] in ("error", "recoveryRequired"):
                raise RuntimeError(value.get("message", "Geri yükleme kontrol edilmeli."))
            return value
        time.sleep(0.15)
    raise RuntimeError("Kapatma henüz tamamlanmadı; ağ durumu yeniden kontrol edilmeli.")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["start", "run", "stop", "recover", "status", "sync", "logs", "configure"])
    parser.add_argument("--auto-reconnect", choices=["on", "off"], default="off")
    parser.add_argument("--language", choices=["en", "tr"], default="en")
    parser.add_argument("--profile", choices=PROFILES, default="strong")
    parser.add_argument("--owner-uid", type=int, default=int(os.environ.get("SUDO_UID", os.getuid())))
    parser.add_argument("--lock-fd", type=int)
    args = parser.parse_args()
    localization.set_language(args.language)
    if args.action == "status":
        print(json.dumps(status(), ensure_ascii=False))
        return
    if args.action == "configure":
        answer = control_request("configure", auto_reconnect=args.auto_reconnect == "on")
        print(json.dumps(answer))
        return
    if args.action in ("stop", "logs"):
        try:
            answer = control_request(args.action)
        except (OSError, ValueError):
            answer = None
        if answer:
            if args.action == "stop":
                print(json.dumps(wait_stopped(), ensure_ascii=False))
            else:
                output(answer["log"])
            return
    if os.geteuid() != 0:
        output("Bu işlem yönetici izni gerektiriyor.", file=sys.stderr)
        sys.exit(PRIVILEGE_REQUIRED)
    os.umask(0o077)
    ensure_state_directory()
    if args.action == "sync":
        print(json.dumps(status(), ensure_ascii=False))
        return
    if args.action == "logs":
        output(read_logs())
        return
    if args.action == "start":
        print(json.dumps(start_background(args.profile, args.owner_uid, args.auto_reconnect == "on")))
        return
    if args.action == "stop":
        s = read_state()
        if s and matches(s.get("pid"), s.get("fp")):
            os.kill(s["pid"], signal.SIGTERM)
            end = time.monotonic() + 30
            while matches(s["pid"], s["fp"]) and time.monotonic() < end:
                time.sleep(0.2)
            if matches(s["pid"], s["fp"]):
                raise RuntimeError("Oturum henüz kapanmadı. Günlüğü kontrol et.")
            publish_status("stopped", message="Bağlantı kapandı; önceki ağ ayarları geri yüklendi.")
            output("Bağlantı kapatıldı.")
            return
        output("Açık oturum yok; kalan ayarlar kontrol ediliyor.")
    if args.lock_fd is not None:
        lock = args.lock_fd
        info, expected = os.fstat(lock), (STATE / "lock").stat()
        if (info.st_dev, info.st_ino) != (expected.st_dev, expected.st_ino):
            raise RuntimeError("Geçersiz oturum kilidi.")
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    else:
        lock = prepare_state()
    control = None
    try:
        if args.action in ("recover", "stop"):
            publish_status("repairing")
            verify_engine()
            s = read_state()
            if s:
                recover(s)
            else:
                output("Geri yüklenecek ayar yok.")
            publish_status("stopped", message="Ağ ayarları kontrol edildi ve geri yüklendi.")
        else:
            if args.auto_reconnect == "on":
                auto_reconnect.set()
            runtime_status.update(owner_uid=args.owner_uid, profile=PROFILES[args.profile][0])
            publish_status("starting")
            control = ControlServer(args.owner_uid)
            control.start()
            for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
                signal.signal(sig, lambda *_: stopping.set())
            supervise(args.profile)
            publish_status("stopped", message="Bağlantı kapandı; önceki ağ ayarları geri yüklendi.")
    except Exception as e:
        publish_status("error", message=str(e), needs_recovery=(STATE / "backup.json").exists())
        raise
    finally:
        if control:
            control.close()
        os.close(lock)

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        output("HATA: " + str(e), file=sys.stderr, flush=True)
        sys.exit(1)
