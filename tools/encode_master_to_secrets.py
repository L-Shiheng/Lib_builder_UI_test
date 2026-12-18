#!/usr/bin/env python3
"""Local helper script: Convert ANY local Master Table (.xlsx / .csv) into a Streamlit Secrets TOML file.

Usage:
    python tools/encode_master_to_secrets.py 你的最新总表.xlsx --password 你的口令 --out secrets_ready.toml
    python tools/encode_master_to_secrets.py 你的最新总表.xlsx --password 你的口令 --sha256
"""

from __future__ import annotations

import argparse
import os
import sys

# Ensure repo root is on sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.method_master import load_master_table
from core.vault import DEFAULT_ADMIN_MOL_FOLDER, encode_master_df_to_secrets_toml


def main() -> None:
    parser = argparse.ArgumentParser(description="将本地标准品总表加密编码为 Streamlit Cloud Secrets TOML 片段")
    parser.add_argument("input_file", help="本地标准品总表路径 (.xlsx 或 .csv)")
    parser.add_argument("--password", default="请替换为你的专属口令", help="管理员解锁口令")
    parser.add_argument("--sha256", action="store_true", help="将口令保存为 SHA-256 哈希（可选，更安全）")
    parser.add_argument("--mol-folder", default=DEFAULT_ADMIN_MOL_FOLDER, help="管理员默认固定 .mol 文件夹路径")
    parser.add_argument("--out", default="secrets_ready.toml", help="输出 TOML 文件路径（默认 secrets_ready.toml）")
    args = parser.parse_args()

    df = load_master_table(args.input_file)
    toml_text = encode_master_df_to_secrets_toml(
        df=df,
        password_plain=args.password,
        use_sha256=args.sha256,
        admin_mol_folder=args.mol_folder,
    )
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(toml_text)

    print(f"[OK] 已编码 {len(df)} 条化合物 -> {args.out} ({len(toml_text):,} 字符 / {len(toml_text)/1024:.1f} KB)")
    print("请复制该文件全部内容，粘贴到 Streamlit Community Cloud → App settings → Secrets 并保存。")
    print("警告：切勿将输出文件提交到 GitHub 仓库！")


if __name__ == "__main__":
    main()
