"""Standalone floating "Astra is listening" overlay.

Runs as its own process (spawned fresh each time the wake word triggers, see
system_control.show_wake_overlay) rather than a thread, since its tkinter mainloop
and Eel's gevent event loop both want the OS main thread - running them in the same
process would deadlock one against the other. A short-lived subprocess sidesteps
that entirely: draw a few seconds of animation, then exit on its own.

Visually echoes the app's existing orb (concentric gold/amber rings, dark
background) without embedding a browser, so it stays lightweight enough to spawn
on every trigger.
"""
import sys
import tkinter as tk

WIDTH, HEIGHT = 120, 120
GOLD = "#FFD700"
AMBER = "#FFB61E"
BG = "#0d0d0d"
DURATION_FRAMES = 90  # ~3 seconds at 33ms/frame
FRAME_MS = 33
LEFT_MARGIN = 24


def main():
    root = tk.Tk()

    screen_height = root.winfo_screenheight()
    x = LEFT_MARGIN
    y = (screen_height - HEIGHT) // 2
    root.geometry(f"{WIDTH}x{HEIGHT}+{x}+{y}")
    root.configure(bg=BG)

    # macOS's system Tk (8.5) reliably fails to map a window that combines
    # overrideredirect() with -topmost/lift() - the window is created but never
    # becomes visible, even though each works fine alone. The unsupported
    # MacWindowStyle command is Tk's own macOS-specific mechanism for a borderless
    # utility window and, unlike overrideredirect, plays correctly with -topmost.
    try:
        root.tk.call("::tk::unsupported::MacWindowStyle", "style", root._w, "plain", "none")
    except tk.TclError:
        root.overrideredirect(True)  # fallback for non-macOS/older Tk builds

    root.attributes("-topmost", True)  # float above every other app/window

    canvas = tk.Canvas(root, width=WIDTH, height=HEIGHT, bg=BG, highlightthickness=0)
    canvas.pack()

    center_x, center_y = WIDTH // 2, HEIGHT // 2
    state = {"frame": 0}

    def draw():
        canvas.delete("all")
        frame = state["frame"]
        pulse = 6 * abs((frame % 30) - 15) / 15.0  # 0 -> 6 -> 0 triangle wave

        outer = 26 + pulse
        middle = 17 + pulse * 0.6
        inner = 9

        canvas.create_oval(
            center_x - outer, center_y - outer, center_x + outer, center_y + outer,
            outline=AMBER, width=2,
        )
        canvas.create_oval(
            center_x - middle, center_y - middle, center_x + middle, center_y + middle,
            outline=GOLD, width=2,
        )
        canvas.create_oval(
            center_x - inner, center_y - inner, center_x + inner, center_y + inner,
            fill=GOLD, outline="",
        )

        state["frame"] += 1
        if state["frame"] < DURATION_FRAMES:
            root.after(FRAME_MS, draw)
        else:
            root.destroy()

    draw()
    root.mainloop()


if __name__ == "__main__":
    sys.exit(main() or 0)
