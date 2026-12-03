import os
import subprocess
from pathlib import Path

MINGW_GCC = "/opt/homebrew/bin/x86_64-w64-mingw32-gcc"


def build_dinput8_dll(src_dir: Path, out_dll: Path) -> Path:
    """Compile mod_src/*.c and mod_src/dinput8.def into an x86-64 dinput8.dll."""
    src_dir = Path(src_dir)
    out_dll = Path(out_dll)
    out_dll.parent.mkdir(parents=True, exist_ok=True)

    c_files = sorted(src_dir.glob("*.c"))
    if not c_files:
        raise FileNotFoundError(f"No .c source files found in {src_dir}")

    def_file = src_dir / "dinput8.def"
    if not def_file.exists():
        raise FileNotFoundError(f"Missing module definition file: {def_file}")

    tmp_dll = out_dll.with_name(out_dll.name + ".tmp")
    cmd = [
        MINGW_GCC,
        "-std=c11",
        "-shared",
        "-static-libgcc",
        "-O2",
        "-Wall",
        "-Wextra",
        "-o",
        str(tmp_dll),
        *[str(p) for p in c_files],
        str(def_file),
    ]
    try:
        subprocess.run(cmd, check=True)
        os.replace(tmp_dll, out_dll)
    except BaseException:
        tmp_dll.unlink(missing_ok=True)
        raise
    return out_dll


DEFAULT_SRC_DIR = Path(__file__).resolve().parent.parent / "mod_src"
DEFAULT_OUT_DLL = Path(__file__).resolve().parent.parent / "NBA 2K17" / "dinput8.dll"


def main() -> int:
    out = build_dinput8_dll(DEFAULT_SRC_DIR, DEFAULT_OUT_DLL)
    print(f"Built {out} ({out.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
