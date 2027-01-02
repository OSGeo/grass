import os
import subprocess
from pathlib import Path


def get_grass_config_path():
    grass_config_path = None
    try:
        grass_config_path = subprocess.run(  # nosec B607: fixed external tool "grass" with no portable absolute path
            ["grass", "--config", "path"], capture_output=True, text=True, check=True
        ).stdout.rstrip()
    except OSError:
        grass_config_path = None
    return grass_config_path


INITIAL_GISBASE = os.getenv("INITIAL_GISBASE") or get_grass_config_path()
INITIAL_PWD = os.getenv("INITIAL_PWD", str(Path.cwd().absolute()))


def map_scripts_paths(old_path):
    if INITIAL_GISBASE is None or INITIAL_PWD is None:
        return old_path
    path = Path(old_path)
    scripts = Path(INITIAL_GISBASE) / "scripts"
    if not path.is_relative_to(scripts):
        return old_path

    # The scripts alias in .coveragerc bypasses the usual root mapping.
    source = Path(INITIAL_PWD)
    direct = source / "scripts" / path.relative_to(scripts)
    if direct.is_file():
        return str(direct)
    if path.parent != scripts:
        return old_path

    name = path.stem if path.suffix == ".py" else path.name
    directory = "temporal" if name.startswith("t.") else "scripts"
    script = source / directory / name / f"{name}.py"
    return str(script) if script.is_file() else old_path


if __name__ == "__main__":
    from coverage import CoverageData

    a = CoverageData(".coverage")
    b = CoverageData(".coverage.fixed_scripts")
    b.update(a, map_path=map_scripts_paths)
    b.write()
