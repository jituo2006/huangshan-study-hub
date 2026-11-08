#!/usr/bin/env python3
"""Launch installed Anki in this project's isolated, ignored test profile."""

import argparse
import hashlib
import importlib.util
import os
from pathlib import Path
import shutil
import socket
import stat
import sys


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--addon-source", type=Path, default=root / "data/vendor/anki-connect")
    parser.add_argument("--headless", action="store_true", help="Use offscreen/software rendering; review through the local preview")
    args = parser.parse_args()
    if args.headless:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        os.environ["QT_QUICK_BACKEND"] = "software"
        os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = "--disable-gpu"
    source = args.addon_source.resolve()
    if not (source / "plugin/__init__.py").is_file() or not (source / "LICENSE").is_file():
        parser.error("需要 AnkiConnect 源码目录，包含 plugin/ 和 LICENSE")
    with socket.socket() as probe:
        probe.settimeout(0.5)
        if probe.connect_ex(("127.0.0.1", 8765)) == 0:
            parser.error("8765 已被占用，请先确认运行中的 Anki；本脚本不会复用其他实例")

    base = root / "data/anki-sandbox"
    base.mkdir(parents=True, exist_ok=True)
    addon = base / "addons21/2055492159"
    shutil.copytree(source / "plugin", addon, dirs_exist_ok=True)
    shutil.copy2(source / "LICENSE", addon / "LICENSE")
    os.environ["ANKI_SINGLE_INSTANCE_KEY"] = "studyhub-" + hashlib.sha256(str(base).encode()).hexdigest()[:16]

    # Qt excludes UF_HIDDEN files when discovering plugins. Stage project-local
    # runtime copies outside the hidden .venv directory; no system Qt is changed.
    if sys.platform == "darwin":
        spec = importlib.util.find_spec("PyQt6")
        plugin_root = Path(spec.origin).parent / "Qt6/plugins" if spec and spec.origin else None
        if plugin_root and plugin_root.is_relative_to(root / ".venv"):
            runtime_root = root / "data/qt-runtime"
            target = runtime_root / "plugins"
            for path in plugin_root.rglob("*"):
                destination = target / path.relative_to(plugin_root)
                if path.is_dir():
                    destination.mkdir(parents=True, exist_ok=True)
                elif path.is_file():
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(path, destination)
                    os.chmod(destination, path.stat().st_mode & 0o777)
                    os.chflags(destination, destination.stat().st_flags & ~stat.UF_HIDDEN)
            libraries = runtime_root / "lib"
            if not libraries.exists():
                libraries.symlink_to(plugin_root.parent / "lib", target_is_directory=True)
            os.environ["QT_PLUGIN_PATH"] = str(target)
            os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"] = str(target / "platforms")
            print("Qt 插件使用 data/qt-runtime 中的项目运行副本。", flush=True)

    from anki.lang import set_lang
    from aqt.profiles import ProfileManager
    import aqt

    set_lang("en")
    manager = ProfileManager(base)
    manager.setupMeta()
    profile = manager.profiles()[0]
    manager.load(profile)
    manager.meta["firstRun"] = False
    manager.meta["defaultLang"] = "en"
    manager.set_update_check(False)
    manager.set_check_for_addon_updates(False)
    manager.profile["autoSync"] = False
    manager.save()
    manager.db.close()
    print("启动项目专用 Anki 测试资料库；资料保存在 data/anki-sandbox，未配置云同步。", flush=True)
    sys.argv = ["anki", "-b", str(base), "-p", profile, "-l", "en"]
    aqt.run()


if __name__ == "__main__":
    main()
