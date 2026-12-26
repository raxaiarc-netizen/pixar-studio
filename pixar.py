#!/usr/bin/env python3
"""Pixar Studio: turn a reference video into a new Pixar-style reel.

The only command you must remember:   python3 pixar.py next
It looks at the project and prints the ONE thing to do now.

  setup                      install everything into .venv (once per computer)
  doctor                     check that this computer is ready
  new NAME --ref FILE|LINK   start a project from a reference video
  next                       what to do now (run it again after every step)
  status                     progress of the project
  study                      measure the reference: shots, camera, words, sound, light
  check [plan|sheets|frames|clips]   test the work of a step
  approve plan|frames|look --by "the user's own words"
  prompts                    write ready-to-paste image and video prompts
  collect [FOLDER]           file finished images/clips from inbox/ (or FOLDER) into the project
  screens                    put app screens on the white phone or laptop screens
  smooth                     optional 48 fps motion smoothing (needs setup --rife)
  music FILE|reference       set the song (or take it from the reference)
  cut                        make the cut list, captions and sound cues from the clips
  build                      render the reel
  qa                         test the finished reel
  use NAME                   switch to another project
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(ROOT, 'tools')
VENV_PY = os.path.join(ROOT, '.venv', 'Scripts' if os.name == 'nt' else 'bin', 'python.exe' if os.name == 'nt' else 'python')
COMMANDS = {'doctor': 'doctor', 'new': 'project', 'use': 'project', 'next': 'nextstep', 'status': 'nextstep', 'study': 'study',
            'check': 'check', 'approve': 'project', 'prompts': 'prompts', 'collect': 'collect', 'screens': 'screens',
            'smooth': 'smooth', 'music': 'music', 'cut': 'cut', 'build': 'build', 'qa': 'qa'}


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ('-h', '--help', 'help'):
        print(__doc__)
        return 0
    cmd = sys.argv[1]
    if cmd == 'setup':
        return subprocess.call([sys.executable, os.path.join(TOOLS, 'setup_env.py'), *sys.argv[2:]])
    if cmd not in COMMANDS:
        print(f'Unknown command "{cmd}". Run: python3 pixar.py next')
        return 2
    if not os.path.exists(VENV_PY):
        print('This computer is not set up yet. Run:  python3 pixar.py setup')
        return 2
    return subprocess.call([VENV_PY, os.path.join(TOOLS, COMMANDS[cmd] + '.py'), cmd, *sys.argv[2:]])


if __name__ == '__main__':
    sys.exit(main())
