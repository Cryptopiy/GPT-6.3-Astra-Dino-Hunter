"""wait.py file text seconds: waits until the text appears, prints the tail"""
import sys, time
f, w, n = sys.argv[1], sys.argv[2], float(sys.argv[3]); t = time.time(); s = ""
while time.time() - t < n:
    try: s = open(f, errors="replace").read()
    except OSError: s = ""
    if w in s: break
    time.sleep(5)
print("\n".join(x[:400] for x in s.splitlines()[-int(sys.argv[4]) if len(sys.argv) > 4 else -12:]))
