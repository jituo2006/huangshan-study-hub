"""Configuration diagnostics, Anki review/preview and a physical UART bridge."""

import argparse
import os
from pathlib import Path
import sys

from . import __version__
from .config import ConfigError, load_config


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="StudyHub framework diagnostics")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    doctor = commands.add_parser("doctor", help="Validate local configuration only")
    doctor.add_argument("--config", type=Path, required=True)
    anki = commands.add_parser("anki", help="Anki review, device bridge or Mac progress view")
    anki.add_argument("action", choices=("check", "review", "serve", "bridge", "monitor"))
    anki.add_argument("--config", type=Path, default=Path("host/config.example.toml"))
    anki.add_argument("--port", type=int, help="Default: 8876 for preview, 8877 for progress")
    args = parser.parse_args(argv)
    try:
        config = load_config(args.config)
    except ConfigError as exc:
        print(f"配置错误：{exc}", file=sys.stderr)
        return 2

    if args.command == "anki":
        port = args.port if args.port is not None else (8876 if args.action == "serve" else 8877)
        if not 1024 <= port <= 65535:
            print("端口应在 1024～65535 之间", file=sys.stderr)
            return 2
        if args.action in {"bridge", "monitor"}:
            import asyncio
            from .device_bridge import run_bridge
            from .monitor import monitor_only
            try:
                run = run_bridge if args.action == "bridge" else monitor_only
                asyncio.run(run(config, port))
            except KeyboardInterrupt:
                pass
            except (OSError, RuntimeError) as exc:
                print(f"配套程序停止：{exc}", file=sys.stderr)
                return 2
            return 0
        if args.action == "serve":
            from .preview import serve
            serve(config, port=port)
            return 0
        import asyncio
        from .anki_cli import check, review
        return asyncio.run(check(config) if args.action == "check" else review(config))

    print(f"StudyHub {__version__}：本地配置格式检查通过")
    print(f"计划链路：{config.transport}；设备名：{config.device_name}")
    print(f"Anki 牌组：{config.anki_deck}（未连接验证）")
    project_state = "已配置" if config.todoist_project.strip() else "未配置"
    token_state = "已设置" if os.environ.get(config.todoist_token_env) else "未设置"
    print(f"Todoist 项目：{project_state}；令牌环境变量：{token_state}")
    print(f"天气城市：{config.city}；时区：{config.timezone}（未请求验证）")
    print("doctor 只检查配置；Anki 可另用 check/review/serve/bridge/monitor；BLE 实物联调待执行，待办与天气尚未接入。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
