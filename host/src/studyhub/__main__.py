"""Local diagnostics only; this entry point does not run a device bridge yet."""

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
    args = parser.parse_args(argv)
    try:
        config = load_config(args.config)
    except ConfigError as exc:
        print(f"配置错误：{exc}", file=sys.stderr)
        return 2

    print(f"StudyHub {__version__}：本地配置格式检查通过")
    print(f"计划链路：{config.transport}；设备名：{config.device_name}")
    print(f"Anki 牌组：{config.anki_deck}（未连接验证）")
    project_state = "已配置" if config.todoist_project.strip() else "未配置"
    token_state = "已设置" if os.environ.get(config.todoist_token_env) else "未设置"
    print(f"Todoist 项目：{project_state}；令牌环境变量：{token_state}")
    print(f"天气城市：{config.city}；时区：{config.timezone}（未请求验证）")
    print("当前仅提供配置和协议框架；BLE、UART 与三个服务尚未接入。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
