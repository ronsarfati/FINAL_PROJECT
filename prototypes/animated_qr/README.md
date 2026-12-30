# Animated QR trial

Question: can a phone read 3 different codes in a row from the screen, fast enough, even from the back of the room?

1. Double-click `run.command` (Mac). The projector page opens; its address for phones is temporary.
   If the public address fails, the launcher uses the Wi-Fi instead: the phone must be on the same Wi-Fi, and its
   "not private" warning must be accepted once (test certificate). `WIFI=1 ./run.command` goes straight to that mode.
2. On the phone, scan the code with the camera app (or type the address), choose a seat, tap **Scan the screen**.
3. Compare the speeds (0.3 s, 0.5 s, 1 s) and distances. Results appear on the right, in memory only.
4. Send a photo, then a video of the screen to another phone: both should be refused.

A check-in needs 3 different signed codes, in order, the newest at most 2.5 s old. A live video call is **not** blocked.

Tests: `python -m pytest` in this folder. Scanner: [jsQR](https://github.com/cozmo/jsQR) 1.4.0 (Apache-2.0), copied in `static/`.
