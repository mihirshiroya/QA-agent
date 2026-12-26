# Local store operator

Run from the checkout after setup. Use a unique UUID per fixture. Stop its
server before resetting. Reset deletes only that fixture's sessions.

    id=$(python -c 'import uuid; print(uuid.uuid4())')
    .venv/bin/python -m demo_store reset "$id"
    STORE_BUILD=A .venv/bin/python -m demo_store serve "$id" 127.0.0.1:18761

The simulated users alice and bob use demo-a and demo-b. Only the operator
sets STORE_VARIANTS (comma-separated lost, total, removal, filters, validation,
clip, price). Never mount the source tree in a browser worker.

## Approved expectations for independent fresh sessions

1. Valid Alice sign-in shows alice.
2. Quantity -1 shows Enter 1 to 99.
3. Paper only hides Pen.
4. Adding Notebook shows Notebook and quantity 1.
5. Updating quantity to 2 shows 2.
6. Reload after adding retains Notebook and 1.
7. Removing the only item shows Cart empty.
8. Two notebooks total $10.
9. Empty shipping address shows Address required.
10. Shipping to 1 Lane shows Order confirmed.

## Local Chromium probe

Install Chromium and FFmpeg on PATH. With the store on port 18761, run

    mkdir -p .browsers/ffmpeg-1013
    ln -sf "$(command -v ffmpeg)" .browsers/ffmpeg-1013/ffmpeg-linux
    .venv/bin/python -m runner.cart trial-1

Use a fresh output name each time. Keep .evidence private. This probe only
uses the seeded local store. It lacks isolation for untrusted staging apps.
