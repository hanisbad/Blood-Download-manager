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

def sign_expired(name, issuer, san, cn, serial_n):
    import datetime, ipaddress
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

    ca_cert = x509.load_pem_x509_certificate((work / (issuer + ".pem")).read_bytes())
    ca_key = serialization.load_pem_private_key((work / (issuer + ".key")).read_bytes(), password=None)
    key = serialization.load_pem_private_key((work / (name + ".key")).read_bytes(), password=None)
    names = []
    for part in san.split(","):
        kind, value = part.split(":", 1)
        if kind == "DNS":
            names.append(x509.DNSName(value))
        elif kind == "IP":
            names.append(x509.IPAddress(ipaddress.ip_address(value)))
    cert = (
        x509.CertificateBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)]))
        .issuer_name(ca_cert.subject)
        .public_key(key.public_key())
        .serial_number(serial_n)
        .not_valid_before(datetime.datetime(2020, 1, 1, tzinfo=datetime.timezone.utc))
        .not_valid_after(datetime.datetime(2020, 1, 2, tzinfo=datetime.timezone.utc))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.KeyUsage(digital_signature=True, key_encipherment=True, content_commitment=False,
                                     data_encipherment=False, key_agreement=False, key_cert_sign=False,
                                     crl_sign=False, encipher_only=False, decipher_only=False), critical=True)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .add_extension(x509.SubjectAlternativeName(names), critical=False)
        .sign(ca_key, hashes.SHA256())
    )
    (work / (name + ".pem")).write_bytes(cert.public_bytes(serialization.Encoding.PEM))

def leaf(name, issuer=None, san="DNS:localhost,IP:127.0.0.1", expired=False):
    global serial
    serial += 1
    dates = ["-not_before", "20200101000000Z", "-not_after", "20200102000000Z"] if expired else ["-days", "2"]
    cn = "localhost" if "localhost" in san else "other.example.invalid"
    ext = "basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\nsubjectAltName=" + san + "\n"
    if issuer is None:
        openssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-sha256", *dates,
                "-keyout", name + ".key", "-out", name + ".pem", "-subj", "/CN=" + cn,
                "-addext", "basicConstraints=critical,CA:FALSE",
                "-addext", "subjectAltName=" + san)
        return
    openssl("req", "-newkey", "rsa:2048", "-nodes", "-sha256", "-keyout", name + ".key",
            "-out", name + ".csr", "-subj", "/CN=" + cn)
    (work / (name + ".ext")).write_text(ext)
    # OpenSSL 3.0 `x509 -req` has no -not_before/-not_after. Sign expired leaves with cryptography.
    if expired:
        sign_expired(name, issuer, san, cn, serial)
        return
    openssl("x509", "-req", "-in", name + ".csr", "-CA", issuer + ".pem", "-CAkey", issuer + ".key",
            "-set_serial", str(serial), "-sha256", *dates, "-extfile", name + ".ext", "-out", name + ".pem")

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
