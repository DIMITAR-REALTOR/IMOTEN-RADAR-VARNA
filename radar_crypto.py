#!/usr/bin/env python3
"""Encryption for everything with personal data that the public repo stores.

Format: MAGIC | salt(16) | nonce(12) | AES-256-GCM(gzip(data)).
Key = PBKDF2-SHA256(secret, salt). The browser loader uses the same format.

  seal FILE...          write FILE.enc next to each file (keeps the original)
  open                  restore every data/**/*.enc to its plaintext file
  pack OUT PATH...      bundle files/directories into one encrypted file
  unpack IN DEST        restore a bundle into DEST
"""
import base64
import glob
import gzip
import io
import os
import sys
import tarfile

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

MAGIC = b"RADAR1"
ITERATIONS = 600_000
MIN_LENGTH = {"RADAR_DATA_KEY": 32, "RADAR_PASSWORD": 14}
SEALED_PATTERNS = (
    "data/properties_varna.csv",
    "data/history/*.csv",
    "data/scrape_checkpoints/**/*.jsonl.gz",
)


def secret(name):
    value = os.environ.get(name, "")
    if len(value) < MIN_LENGTH[name]:
        raise SystemExit(f"{name} липсва или е под {MIN_LENGTH[name]} знака")
    return value


def _key(password, salt):
    return PBKDF2HMAC(hashes.SHA256(), 32, salt, ITERATIONS).derive(password.encode("utf-8"))


def encrypt(data, password):
    salt, nonce = os.urandom(16), os.urandom(12)
    body = AESGCM(_key(password, salt)).encrypt(nonce, gzip.compress(data, mtime=0), MAGIC)
    return MAGIC + salt + nonce + body


def decrypt(blob, password):
    if blob[:6] != MAGIC:
        raise ValueError("Непознат формат")
    body = AESGCM(_key(password, blob[6:22])).decrypt(blob[22:34], blob[34:], MAGIC)
    return gzip.decompress(body)


def _read(path):
    with open(path, "rb") as handle:
        return handle.read()


def _write(path, data):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path + ".tmp", "wb") as handle:
        handle.write(data)
    os.replace(path + ".tmp", path)


def seal(paths, key):
    """Encrypt changed files only, so append-only archives stay unchanged."""
    written = 0
    for path in paths:
        data, target = _read(path), path + ".enc"
        if os.path.exists(target) and decrypt(_read(target), key) == data:
            continue
        blob = encrypt(data, key)
        if decrypt(blob, key) != data:
            raise SystemExit(f"Проверката на {path} не мина")
        _write(target, blob)
        written += 1
    return written


def open_sealed(paths, key):
    for path in paths:
        _write(path[:-len(".enc")], decrypt(_read(path), key))


def pack(out, paths, key):
    buffer = io.BytesIO()
    count = 0
    with tarfile.open(fileobj=buffer, mode="w") as archive:
        for path in paths:
            if os.path.isdir(path):
                for name in sorted(os.listdir(path)):
                    archive.add(os.path.join(path, name), arcname=name)
                    count += 1
            elif os.path.isfile(path):
                archive.add(path, arcname=os.path.basename(path))
                count += 1
    if count:
        _write(out, encrypt(buffer.getvalue(), key))
    return count


def unpack(source, destination, key):
    if not os.path.exists(source):
        return False
    os.makedirs(destination, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(decrypt(_read(source), key))) as archive:
        archive.extractall(destination, filter="data")
    return True


LOADER = """<!doctype html>
<html lang="bg"><head><meta charset="utf-8"><meta name="robots" content="noindex,nofollow">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Имотен радар - Варна</title>
<style>body{font:15px -apple-system,sans-serif;background:#faf9f5;display:flex;justify-content:center;padding-top:20vh}
form{width:260px;text-align:center}input,button{width:100%;box-sizing:border-box;padding:10px;margin-top:10px;font-size:16px}</style>
</head><body><form id="f"><b>Имотен радар - Варна</b>
<input id="p" type="password" placeholder="Парола" autocomplete="current-password" required>
<button>Влез</button><p id="m"></p></form>
<script type="text/plain" id="d">__PAYLOAD__</script>
<script>
document.getElementById('f').addEventListener('submit', async (e) => {
  e.preventDefault();
  const msg = document.getElementById('m');
  msg.textContent = 'Отключване...';
  try {
    const raw = Uint8Array.from(atob(document.getElementById('d').textContent), c => c.charCodeAt(0));
    const base = await crypto.subtle.importKey('raw',
      new TextEncoder().encode(document.getElementById('p').value), 'PBKDF2', false, ['deriveKey']);
    const key = await crypto.subtle.deriveKey(
      {name: 'PBKDF2', hash: 'SHA-256', salt: raw.slice(6, 22), iterations: __ITERATIONS__},
      base, {name: 'AES-GCM', length: 256}, false, ['decrypt']);
    const plain = await crypto.subtle.decrypt(
      {name: 'AES-GCM', iv: raw.slice(22, 34), additionalData: raw.slice(0, 6)}, key, raw.slice(34));
    const stream = new Blob([plain]).stream().pipeThrough(new DecompressionStream('gzip'));
    const html = await new Response(stream).text();
    document.open(); document.write(html); document.close();
  } catch (err) {
    msg.textContent = 'Грешна парола.';
  }
});
</script></body></html>
"""


def lock_page(html, password):
    payload = base64.b64encode(encrypt(html.encode("utf-8"), password)).decode("ascii")
    return LOADER.replace("__ITERATIONS__", str(ITERATIONS)).replace("__PAYLOAD__", payload)


def main(argv):
    command, args = argv[0], argv[1:]
    if command == "check":
        for name in MIN_LENGTH:
            secret(name)
        return 0
    key = secret("RADAR_DATA_KEY")
    if command == "seal":
        paths = args or [p for pat in SEALED_PATTERNS for p in glob.glob(pat, recursive=True)]
        print(f"Криптирани файлове: {seal(sorted(paths), key)} от {len(paths)}")
    elif command == "open":
        paths = [p for pat in SEALED_PATTERNS for p in glob.glob(pat + ".enc", recursive=True)]
        open_sealed(sorted(paths), key)
        print(f"Отключени файлове: {len(paths)}")
    elif command == "pack":
        print(f"Пакетирани: {pack(args[0], args[1:], key)}")
    elif command == "unpack":
        print("Отключен пакет" if unpack(args[0], args[1], key) else f"Няма пакет {args[0]}")
    else:
        raise SystemExit(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
