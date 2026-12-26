"""Install everything this project needs. Uses only Python's standard library.
usage: python3 pixar.py setup [--rife]     (--rife also downloads the optional 430 MB motion smoother)"""
import os
import platform
import shutil
import subprocess
import sys
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VENV = os.path.join(ROOT, '.venv')
PY = os.path.join(VENV, 'Scripts' if os.name == 'nt' else 'bin', 'python.exe' if os.name == 'nt' else 'python')
GOOD = [(3, 10), (3, 11), (3, 12), (3, 13)]


def find_python():
    """faster-whisper needs a Python that has ready-made packages; the newest release often has none yet."""
    if sys.version_info[:2] in GOOD:
        return [sys.executable]
    for a, b in ((3, 12), (3, 11), (3, 13), (3, 10)):
        exe = shutil.which(f'python{a}.{b}')
        if exe:
            return [exe]
        if os.name == 'nt' and shutil.which('py') and subprocess.run(['py', f'-{a}.{b}', '-V'], capture_output=True).returncode == 0:
            return ['py', f'-{a}.{b}']
    return [sys.executable]


def main():
    if not os.path.exists(PY):
        uv = shutil.which('uv')
        if uv and sys.version_info[:2] not in GOOD:
            subprocess.run([uv, 'venv', '--python', '3.12', '--seed', VENV], check=True)
        else:
            subprocess.run([*find_python(), '-m', 'venv', VENV], check=True)
    print('Installing packages (a few minutes the first time) ...', flush=True)
    req = os.path.join(ROOT, 'requirements.txt')
    if shutil.which('uv'):
        subprocess.run([shutil.which('uv'), 'pip', 'install', '-q', '--python', PY, '-r', req], check=True)
    else:
        subprocess.run([PY, '-m', 'pip', 'install', '-q', '--disable-pip-version-check', '-r', req], check=True)
    if not (shutil.which('ffmpeg') and shutil.which('ffprobe')):
        print('FFmpeg is not installed: adding a private copy ...', flush=True)
        subprocess.run([PY, '-m', 'pip', 'install', '-q', 'static-ffmpeg'], check=True)
        subprocess.run([PY, '-c', 'import static_ffmpeg; static_ffmpeg.add_paths()'], check=True)
    if '--rife' in sys.argv:
        kind = {'Darwin': 'macos', 'Windows': 'windows'}.get(platform.system(), 'ubuntu')
        name = f'rife-ncnn-vulkan-20221029-{kind}'
        dest = os.path.join(ROOT, 'vendor')
        if not os.path.isdir(os.path.join(dest, name)):
            os.makedirs(dest, exist_ok=True)
            z = os.path.join(dest, name + '.zip')
            print('Downloading the motion smoother (about 430 MB) ...', flush=True)
            urllib.request.urlretrieve(f'https://github.com/nihui/rife-ncnn-vulkan/releases/download/20221029/{name}.zip', z)
            with zipfile.ZipFile(z) as f:
                f.extractall(dest)
            os.remove(z)
        exe = os.path.join(dest, name, 'rife-ncnn-vulkan' + ('.exe' if kind == 'windows' else ''))
        if os.name != 'nt':
            os.chmod(exe, 0o755)
    return subprocess.call([PY, os.path.join(ROOT, 'tools', 'doctor.py'), 'doctor'])


if __name__ == '__main__':
    sys.exit(main())
