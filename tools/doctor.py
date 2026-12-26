"""Is this computer ready?"""
import glob
import os
import shutil
import sys
import types

from common import ROOT

bad = 0
sys.modules.setdefault('av', types.ModuleType('av'))


def line(ok, name, fix=''):
    global bad
    print(('  OK    ' if ok else '  MISSING ') + name + ('' if ok else f'  ->  {fix}'))
    bad += not ok


print('Pixar Studio check')
line(sys.version_info >= (3, 10), f'Python {sys.version.split()[0]}', 'install Python 3.12 and run setup again')
for m, p in (('numpy', 'numpy'), ('cv2', 'opencv'), ('PIL', 'Pillow'), ('faster_whisper', 'faster-whisper')):
    try:
        __import__(m)
        line(True, p)
    except Exception as e:                                   # a broken binary package counts as missing too
        line(False, p, f'run: python3 pixar.py setup   ({type(e).__name__})')
line(bool(shutil.which('ffmpeg') and shutil.which('ffprobe')), 'FFmpeg', 'macOS: brew install ffmpeg | Windows: winget install ffmpeg | Linux: sudo apt install ffmpeg')
free = shutil.disk_usage(ROOT).free / 1e9
line(free > 3, f'{free:.0f} GB free disk space', 'free at least 3 GB')
r = glob.glob(os.path.join(ROOT, 'vendor', 'rife-ncnn-vulkan-*'))
print('  ' + ('OK    motion smoother (RIFE)' if r else 'optional: motion smoother is off. Add it with: python3 pixar.py setup --rife'))
print('  note  the speech model (about 480 MB) downloads by itself the first time it is needed')
print('READY. Next:  python3 pixar.py next' if not bad else f'{bad} thing(s) to fix above.')
sys.exit(1 if bad else 0)
