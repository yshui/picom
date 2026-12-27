#!/usr/bin/env python3
# Behavioral test for _NET_WM_OPAQUE_REGION support.
#
# Uses a window with an alpha channel, since that is the only kind of window
# the property makes a difference for, and asserts picom's debug log reflects
# each transition:
#   1. region set BEFORE mapping (how most clients do it),
#   2. region replaced while mapped (PropertyNotify path),
#   3. region deleted (the whole window is transparent again).

import os
import time

import xcffib
import xcffib.xproto as xproto
from common import set_window_name, set_window_state, to_atom

LOG_FILE = os.path.join(os.getcwd(), "log")


def wait_for_log(pattern, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with open(LOG_FILE) as f:
                if pattern in f.read():
                    return
        except FileNotFoundError:
            pass
        time.sleep(0.1)
    raise AssertionError(f"timed out waiting for {pattern!r} in picom log")


conn = xcffib.connect()
setup = conn.get_setup()
screen = setup.roots[0]
root = screen.root

# Find a 32-bit TrueColor visual, fall back to the root visual if the server
# doesn't have one. The property handling is the same either way.
depth = screen.root_depth
visual = screen.root_visual
for d in screen.allowed_depths:
    if d.depth != 32:
        continue
    for v in d.visuals:
        if v._class == xproto.VisualClass.TrueColor:
            depth = 32
            visual = v.visual_id
            break

colormap = conn.generate_id()
conn.core.CreateColormapChecked(
    xproto.ColormapAlloc._None, colormap, root, visual).check()

wid = conn.generate_id()
conn.core.CreateWindowChecked(
    depth, wid, root, 0, 0, 200, 200, 0,
    xproto.WindowClass.InputOutput, visual,
    xproto.CW.BackPixel | xproto.CW.BorderPixel | xproto.CW.Colormap,
    [0, 0, colormap]).check()
set_window_name(conn, wid, "opaque_region_test")
set_window_state(conn, wid, 1)

opaque_atom = to_atom(conn, "_NET_WM_OPAQUE_REGION")

# 1. Two disjoint rects, set before the window is ever mapped.
rects = [0, 0, 100, 50, 0, 150, 100, 50]
conn.core.ChangePropertyChecked(
    xproto.PropMode.Replace, wid, opaque_atom, xproto.Atom.CARDINAL,
    32, len(rects), rects).check()
conn.core.MapWindowChecked(wid).check()
wait_for_log("Opaque region of window")
wait_for_log("2 rects")

# 2. Replace with a single rect covering the whole window while mapped.
rects = [0, 0, 200, 200]
conn.core.ChangePropertyChecked(
    xproto.PropMode.Replace, wid, opaque_atom, xproto.Atom.CARDINAL,
    32, len(rects), rects).check()
wait_for_log("1 rects")

# 3. Delete the property.
conn.core.DeletePropertyChecked(wid, opaque_atom).check()
wait_for_log("cleared")

conn.core.UnmapWindowChecked(wid).check()
conn.core.DestroyWindowChecked(wid).check()
