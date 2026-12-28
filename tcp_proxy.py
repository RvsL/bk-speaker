#!/usr/bin/env python3
"""Dumb TCP proxy for home bench only: forwards 0.0.0.0:8765 -> agnt-p-app03:8765 over NetBird VPN.
Zero local AI/STT/TTS/wake computation. In the office, ESP32 connects directly to agnt-p-app03:8765.
"""
import os
import socket
import threading

LISTEN_HOST = os.environ.get("PROXY_HOST", "0.0.0.0")
LISTEN_PORT = int(os.environ.get("PROXY_PORT", "8765"))
UPSTREAM_HOST = os.environ.get("UPSTREAM_HOST", "agnt-p-app03")
UPSTREAM_PORT = int(os.environ.get("UPSTREAM_PORT", "8765"))


def pipe(src: socket.socket, dst: socket.socket) -> None:
    try:
        while True:
            data = src.recv(16384)
            if not data:
                break
            dst.sendall(data)
    except OSError:
        pass
    finally:
        try:
            dst.shutdown(socket.SHUT_WR)
        except OSError:
            pass


def handle(client: socket.socket, addr) -> None:
    upstream = None
    try:
        upstream = socket.create_connection((UPSTREAM_HOST, UPSTREAM_PORT), timeout=15)
        upstream.settimeout(None)
        client.settimeout(None)
        t1 = threading.Thread(target=pipe, args=(client, upstream), daemon=True)
        t2 = threading.Thread(target=pipe, args=(upstream, client), daemon=True)
        t1.start()
        t2.start()
        t1.join()
        t2.join()
    except OSError as e:
        print(f"[PROXY ERR] {addr} -> {UPSTREAM_HOST}:{UPSTREAM_PORT}: {e}", flush=True)
    finally:
        client.close()
        if upstream is not None:
            upstream.close()


if __name__ == "__main__":
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((LISTEN_HOST, LISTEN_PORT))
    srv.listen(32)
    print(f"[TCP-PROXY] {LISTEN_HOST}:{LISTEN_PORT} -> {UPSTREAM_HOST}:{UPSTREAM_PORT}", flush=True)
    while True:
        c, a = srv.accept()
        threading.Thread(target=handle, args=(c, a), daemon=True).start()
