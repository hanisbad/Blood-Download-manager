#!/usr/bin/env python3
"""W1-2f: HTTPS trust and verification checks (library-agnostic behaviour).

Every run generates its own test CAs and leaf certificates in a temp folder.
Nothing is installed in the system certificate store.
Usage: BDM_BIN=dist/linux/blooddm python3 tests/linux/wish1_tls.py
Exit 0 = pass. No retries.
"""
import hashlib, os, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
BIN = os.environ.get("BDM_BIN") or str(HERE.parent.parent / "dist" / "linux" / "blooddm")
if not os.path.isfile(BIN) or not os.access(BIN, os.X_OK):
    print("FAIL: set BDM_BIN to the Linux BDM executable"); sys.exit(2)
BIN = str(Path(BIN).resolve())
work = Path(tempfile.mkdtemp(prefix="bdm-tls-"))
servers = []
failures = 0

def openssl(*args):
    p = subprocess.run(["openssl", *map(str, args)], cwd=work, capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError("openssl " + " ".join(map(str, args)) + ": " + p.stderr)

def ca(name):
    openssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-sha256", "-days", "2",
            "-keyout", name + ".key", "-out", name + ".pem", "-subj", "/CN=BDM " + name,
            "-addext", "basicConstraints=critical,CA:TRUE",
            "-addext", "keyUsage=critical,keyCertSign,cRLSign")

serial = 10
X509_HELP = subprocess.run(["openssl", "x509", "-help"], capture_output=True, text=True)
HAS_X509_DATES = "-not_before" in (X509_HELP.stdout + X509_HELP.stderr)

def sign_leaf(name, issuer, dates):
    # OpenSSL 3.2+ accepts -not_before/-not_after on `x509 -req`. OpenSSL 3.0
    # (Ubuntu 24.04) does not, so expired leaves are signed with `openssl ca`.
    if HAS_X509_DATES or "-days" in dates:
        openssl("x509", "-req", "-in", name + ".csr", "-CA", issuer + ".pem", "-CAkey", issuer + ".key",
                "-set_serial", str(serial), "-sha256", *dates, "-extfile", name + ".ext", "-out", name + ".pem")
        return
    cnf = work / (name + ".cnf")
    index = work / (name + ".index")
    serial_file = work / (name + ".serial")
    newcerts = work / (name + ".certs")
    newcerts.mkdir()
    index.write_text("")
    serial_file.write_text("%02X\n" % serial)
    cnf.write_text(
        "[ca]\ndefault_ca=CA_default\n[CA_default]\n"
        "database=%s\nserial=%s\nnew_certs_dir=%s\n"
        "certificate=%s\nprivate_key=%s\ndefault_md=sha256\npolicy=policy\n"
        "copy_extensions=copy\nunique_subject=no\n"
        "[policy]\ncommonName=supplied\n" % (
            index, serial_file, newcerts, work / (issuer + ".pem"), work / (issuer + ".key")))
    openssl("ca", "-batch", "-config", str(cnf), "-in", name + ".csr", "-out", name + ".pem",
            "-startdate", "20200101000000Z", "-enddate", "20200102000000Z", "-extfile", name + ".ext")

def leaf(name, issuer=None, san="DNS:localhost,IP:127.0.0.1", expired=False):
    global serial
    serial += 1
    dates = ["-not_before", "20200101000000Z", "-not_after", "20200102000000Z"] if expired else ["-days", "2"]
    cn = "localhost" if "localhost" in san else "other.example.invalid"
    ext = "basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\nsubjectAltName=" + san + "\n"
    if issuer is None:
        req_dates = dates if (not expired or HAS_X509_DATES) else ["-days", "2"]
        openssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-sha256", *req_dates,
                "-keyout", name + ".key", "-out", name + ".pem", "-subj", "/CN=" + cn,
                "-addext", "basicConstraints=critical,CA:FALSE",
                "-addext", "subjectAltName=" + san)
        return
    openssl("req", "-newkey", "rsa:2048", "-nodes", "-sha256", "-keyout", name + ".key",
            "-out", name + ".csr", "-subj", "/CN=" + cn)
    (work / (name + ".ext")).write_text(ext)
    sign_leaf(name, issuer, dates)

def serve(name):
    p = subprocess.Popen([sys.executable, str(HERE / "lib" / "range_server.py"), "--root", str(work / "root"),
                          "--tls-cert", str(work / (name + ".pem")), "--tls-key", str(work / (name + ".key"))],
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                         env={**os.environ, "RANGE_SERVER_LOG": ""})
    servers.append(p)
    line = p.stdout.readline().split()
    if len(line) != 2 or line[0] != "PORT":
        raise RuntimeError("HTTPS server did not start for " + name)
    port = line[1]
    # Server self-test: the HTTPS endpoint is up and serves the fixture.
    c = subprocess.run(["curl", "-s", "-k", "-o", "/dev/null", "-w", "%{http_code}", "--max-time", "10",
                        "--noproxy", "*", "-I", "https://127.0.0.1:%s/fixture.bin" % port],
                       capture_output=True, text=True)
    if c.stdout != "200":
        raise RuntimeError("HTTPS server self-test failed for %s (%s)" % (name, c.stdout))
    return port

def check(name, port, trust, success=False):
    global failures
    dest = work / name
    dest.mkdir()
    out = dest / "download.bin"
    env = dict(os.environ)
    env.pop("SSL_CERT_FILE", None)
    if trust:
        env["SSL_CERT_FILE"] = str(work / (trust + ".pem"))
    env["BLOOD_DM_HOME"] = str(work / ("profile-" + name))
    try:
        p = subprocess.run([BIN, "--get", "https://127.0.0.1:%s/fixture.bin" % port, str(out), "8", sha],
                           cwd=dest, env=env, capture_output=True, timeout=60)
        rc = p.returncode
        detail = (p.stdout + p.stderr).decode("utf8", "replace").strip().replace("\n", " ")[:300]
    except subprocess.TimeoutExpired:
        rc, detail = "timeout", ""
    files = [str(f.relative_to(dest)) for f in dest.rglob("*")]
    if success:
        ok = rc == 0 and out.is_file() and hashlib.sha256(out.read_bytes()).hexdigest() == sha
    else:
        ok = rc == 1 and not files
    if ok:
        print("PASS %s (exit %s)" % (name, rc))
    else:
        failures += 1
        print("FAIL %s (exit %s, files %s): %s" % (name, rc, files, detail))

try:
    (work / "root").mkdir()
    data = bytes((i * 31 + 7) % 256 for i in range(65536)) * 4
    (work / "root" / "fixture.bin").write_bytes(data)
    sha = hashlib.sha256(data).hexdigest()

    ca("test-ca")
    ca("other-ca")
    leaf("selfsigned")
    leaf("good", "test-ca")
    leaf("wronghost", "test-ca", san="DNS:other.example.invalid")
    leaf("wrongca", "other-ca")
    leaf("expired", "test-ca", expired=True)

    ports = {n: serve(n) for n in ["selfsigned", "good", "wronghost", "wrongca", "expired"]}

    # Negative checks first: they must hold even for a client that does not yet honour SSL_CERT_FILE.
    check("1-unset-untrusted-selfsigned", ports["selfsigned"], None)
    check("2a-trusted-ca-hostname-mismatch", ports["wronghost"], "test-ca")
    check("2b-trusted-ca-wrong-ca", ports["wrongca"], "test-ca")
    check("2c-trusted-ca-expired", ports["expired"], "test-ca")
    check("2d-trusted-ca-untrusted-selfsigned", ports["selfsigned"], "test-ca")
    check("3-unset-private-ca", ports["good"], None)
    # Positive control: proves the negative cases are not passing merely because HTTPS is broken.
    check("4-trusted-ca-valid-cert", ports["good"], "test-ca", success=True)
except Exception as e:
    failures += 1
    print("FAIL setup:", e)
finally:
    for p in servers:
        p.terminate()
    for p in servers:
        try: p.wait(timeout=5)
        except subprocess.TimeoutExpired: p.kill()
    shutil.rmtree(work, ignore_errors=True)

print("W1-2f TLS: " + ("FAIL" if failures else "PASS"))
sys.exit(1 if failures else 0)
