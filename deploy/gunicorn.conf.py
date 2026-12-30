"""One process with threads: SQLite lives on one disk, and a page takes a few milliseconds."""
import os

bind = f"0.0.0.0:{os.environ.get('PORT', '8000')}"
workers = 1
threads = 8  # each password check needs 32 MB for a moment: more threads could fill a small server
timeout = 60
keepalive = 65  # longer than the proxy's 60 s, so that it never reuses a closed connection
worker_tmp_dir = "/dev/shm" if os.path.isdir("/dev/shm") else None
accesslog = None  # addresses contain codes, and visitors' network addresses are not needed
preload_app = True  # a missing setting stops the start with its message, instead of restarting for ever
