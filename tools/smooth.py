"""Optional: double the clips to 48 real frames per second (RIFE v4.6), so the sped-up 30 fps edit has no judder. Needs: setup --rife"""
import glob
import os
import shutil
import subprocess
import sys

import numpy as np

from common import ROOT, clip_path, die, ff, get_plan, load, probe, project_dir, read_img, real_shots
from build import video_source


def main():
    P = project_dir()
    r = glob.glob(os.path.join(os.environ.get('RIFE_DIR') or os.path.join(ROOT, 'vendor', 'rife-ncnn-vulkan-*'), 'rife-ncnn-vulkan*'))
    exe = next((x for x in r if os.path.isfile(x) and (x.endswith('.exe') or '.' not in os.path.basename(x))), None)
    if not exe:
        die('the motion smoother is not installed. It is optional. To add it (430 MB):  python3 pixar.py setup --rife')
    model = os.path.join(os.path.dirname(exe), 'rife-v4.6')
    os.makedirs(os.path.join(P, 'smooth'), exist_ok=True)
    lock = os.path.join(P, 'smooth', 'running')
    try:
        os.close(os.open(lock, os.O_CREAT | os.O_EXCL))
    except FileExistsError:
        die(f'smoothing is already running in this project. If it is not, delete {lock}')
    try:
        for s in real_shots(get_plan(P)):
            i = s['id']
            if sys.argv[2:] and i not in sys.argv[2:]:          # smooth S04 S07: only these
                continue
            if not clip_path(P, i) or s.get('screen'):         # app screens switch pages hard: in-between frames would smear them
                continue
            src, out = clip_path(P, i), os.path.join(P, 'smooth', i + '.mp4')
            if os.path.exists(out) and os.path.getmtime(out) >= os.path.getmtime(src):
                continue
            info, tmp = probe(src), os.path.join(P, 'smooth', 'tmp_' + i)
            if info['fps'] > 40:
                continue
            shutil.rmtree(tmp, ignore_errors=True)
            a, b = os.path.join(tmp, 'a'), os.path.join(tmp, 'b')
            os.makedirs(a); os.makedirs(b)
            m = 'bt709' if info.get('space') == 'bt709' else 'bt601'
            ff('-i', src, '-fps_mode', 'passthrough', '-vf', f'scale=in_color_matrix={m}:in_range=tv,format=rgb24', os.path.join(a, '%08d.png'))
            F = sorted(glob.glob(os.path.join(a, '*.png')))
            hold = load(os.path.join(P, 'clips', 'qc', i + '.json'), {}).get('start_hold', 0)
            if hold == 1 and len(F) > 3:                        # the clip starts frozen for one frame: rebuild that frame
                subprocess.run([exe, '-0', F[0], '-1', F[2], '-o', F[1], '-m', model, '-s', '0.5'], check=True, capture_output=True)
            if subprocess.run([exe, '-i', a, '-o', b, '-m', model, '-n', str(2 * len(F)), '-f', '%08d.png'], capture_output=True).returncode or len(os.listdir(b)) != 2 * len(F):
                die(f'{i}: the smoother failed. Skip this step: it is optional.')
            if np.abs(read_img(os.path.join(b, '00000001.png')).astype(int) - read_img(F[0])).max() > 0:
                die(f'{i}: the smoother changed the original frames')
            ff('-framerate', 2 * info['fps'], '-i', os.path.join(b, '%08d.png'), '-vf', f'scale=out_color_matrix={m}:out_range=tv,format=yuv420p', '-c:v', 'libx264', '-crf', 13,
               *(['-colorspace', 'bt709'] if m == 'bt709' else []), out + '.tmp.mp4')
            os.replace(out + '.tmp.mp4', out)
            shutil.rmtree(tmp)
            print(f'{i}: {len(F)} -> {2 * len(F)} frames', flush=True)
    finally:
        os.remove(lock)
    print('Done. The build uses the smooth clips by itself.')


if __name__ == '__main__':
    main()
