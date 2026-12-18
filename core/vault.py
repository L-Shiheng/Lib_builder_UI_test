"""Private Master Table Vault backed by Streamlit Secrets (v3.0).

Security model:
- No proprietary standard compound list is ever stored in the GitHub repository.
- Public / guest visitors start with `master_df = None` and can upload their own Excel/CSV
  (stored strictly in their isolated browser session RAM) or download a standardized blank template.
- Admin unlocks their private Master Table stored in Streamlit Cloud Secrets (`MASTER_TABLE_CSV_GZ_B64`)
  using a password verified via constant-time `hmac.compare_digest` (supports plaintext `ADMIN_PASSWORD`
  or salted/plain SHA-256 `ADMIN_PASSWORD_SHA256`).
"""

from __future__ import annotations

import base64
import gzip
import hashlib
import hmac
import io
import textwrap
from typing import Any, Optional, Tuple

import pandas as pd

from core.method_master import load_master_table

DEFAULT_PUBLIC_MOL_FOLDER = r"D:\Shimadzu_Library\mol"
DEFAULT_ADMIN_MOL_FOLDER = r"D:\OneDrive - SHIMADZU\MOL"


def _safe_get_secret(key: str, default: Any = None) -> Any:
    """Safely read a key from st.secrets without raising if secrets.toml does not exist."""
    try:
        import streamlit as st
        if key in st.secrets:
            return st.secrets[key]
    except Exception:
        pass
    return default


def has_admin_vault_configured() -> bool:
    """Return True if an admin password AND a private master payload exist in Streamlit Secrets."""
    has_pwd = bool(str(_safe_get_secret("ADMIN_PASSWORD_SHA256", "") or "").strip()) or bool(
        str(_safe_get_secret("ADMIN_PASSWORD", "") or "").strip()
    )
    has_data = bool(str(_safe_get_secret("MASTER_TABLE_CSV_GZ_B64", "") or "").strip()) or bool(
        str(_safe_get_secret("MASTER_TABLE_XLSX_GZ_B64", "") or "").strip()
    )
    return has_pwd and has_data


def verify_admin_password(input_password: str) -> Tuple[bool, str]:
    """Verify admin password using constant-time comparison. Fails closed if unconfigured."""
    pwd_in = (input_password or "").strip()
    if not pwd_in:
        return False, "请输入管理员解锁口令。"

    sha_target = str(_safe_get_secret("ADMIN_PASSWORD_SHA256", "") or "").strip().lower()
    plain_target = str(_safe_get_secret("ADMIN_PASSWORD", "") or "").strip()

    if not sha_target and not plain_target:
        return False, "后台尚未配置管理员口令（请在 Streamlit Cloud → App settings → Secrets 中配置 ADMIN_PASSWORD）。"

    if sha_target:
        in_hash = hashlib.sha256(pwd_in.encode("utf-8")).hexdigest().lower()
        if hmac.compare_digest(in_hash, sha_target):
            return True, "验证通过"
        return False, "口令错误，请重试。"

    if hmac.compare_digest(pwd_in, plain_target):
        return True, "验证通过"
    return False, "口令错误，请重试。"


def get_admin_default_mol_folder() -> str:
    """Return private admin default MOL folder from Secrets (falls back to OneDrive path only when unlocked)."""
    val = str(_safe_get_secret("ADMIN_DEFAULT_MOL_FOLDER", "") or "").strip()
    return val or DEFAULT_ADMIN_MOL_FOLDER


def decode_master_b64_payload(b64_payload: str) -> pd.DataFrame:
    """Decode a gzip+base64 encoded CSV or XLSX payload into a standardized Master DataFrame."""
    clean_b64 = "".join(str(b64_payload).split())
    compressed = base64.b64decode(clean_b64)
    raw_bytes = gzip.decompress(compressed)
    return load_master_table(raw_bytes)


def load_private_master_from_secrets() -> Tuple[Optional[pd.DataFrame], str]:
    """Load and decode the private Master Table from Streamlit Secrets."""
    csv_b64 = str(_safe_get_secret("MASTER_TABLE_CSV_GZ_B64", "") or "").strip()
    xlsx_b64 = str(_safe_get_secret("MASTER_TABLE_XLSX_GZ_B64", "") or "").strip()
    payload = csv_b64 or xlsx_b64
    if not payload:
        return None, "Secrets 中未找到私有总表密文（MASTER_TABLE_CSV_GZ_B64）。"
    try:
        df = decode_master_b64_payload(payload)
        return df, f"成功载入私有标准品总表（共 {len(df)} 条）"
    except Exception as exc:
        return None, f"私有总表解码失败：{exc}"


def encode_master_df_to_b64(df: pd.DataFrame) -> str:
    """Serialize Master DataFrame as UTF-8 CSV -> gzip(9) -> Base64 string (~15-20 KB for 180 rows)."""
    csv_bytes = df.to_csv(index=False).encode("utf-8")
    gz_bytes = gzip.compress(csv_bytes, compresslevel=9)
    return base64.b64encode(gz_bytes).decode("ascii")


def encode_master_df_to_secrets_toml(
    df: pd.DataFrame,
    password_plain: str = "请替换为你的专属口令",
    use_sha256: bool = False,
    admin_mol_folder: str = DEFAULT_ADMIN_MOL_FOLDER,
) -> str:
    """Build a ready-to-paste Streamlit Secrets TOML snippet containing password + compressed Master Table."""
    b64_str = encode_master_df_to_b64(df)
    wrapped_b64 = "\n".join(textwrap.wrap(b64_str, width=100))
    mol_escaped = admin_mol_folder.replace("\\", "\\\\")

    lines = [
        "# =====================================================================",
        "# 岛津 HRAM 建库工作台 v3.0 — Streamlit Cloud Secrets 私有配置",
        "# 请完整复制到 Streamlit Cloud → App settings → Secrets 保存即可",
        "# （切勿将本文件内容上传到 GitHub 仓库！）",
        "# =====================================================================",
        "",
    ]
    if use_sha256:
        pwd_hash = hashlib.sha256(password_plain.encode("utf-8")).hexdigest()
        lines.append(f'ADMIN_PASSWORD_SHA256 = "{pwd_hash}"')
    else:
        safe_pwd = password_plain.replace('"', '\\"')
        lines.append(f'ADMIN_PASSWORD = "{safe_pwd}"')

    lines.extend(
        [
            f'ADMIN_DEFAULT_MOL_FOLDER = "{mol_escaped}"',
            "",
            f"# 私有总表密文（共 {len(df)} 条化合物，UTF-8 CSV + gzip + Base64，约 {len(b64_str)/1024:.1f} KB）",
            'MASTER_TABLE_CSV_GZ_B64 = """',
            wrapped_b64,
            '"""',
            "",
        ]
    )
    return "\n".join(lines)


def build_blank_master_template_xlsx() -> bytes:
    """Generate a standardized public blank Master Table Excel template with 2 textbook examples."""
    sample_rows = [
        {
            "化合物ID": "STD001",
            "原始方法表名称": "示例-咖啡因",
            "标准中文名": "咖啡因",
            "英文名": "Caffeine",
            "分类": "示例标准品",
            "极性": "+",
            "分子式": "C8H10N4O2",
            "理论单同位素分子量": 194.080376,
            "默认加合离子": "[M+H]+",
            "理论前体_m/z": 195.087652,
            "参考RT(min)": 5.20,
            "原MRM_定量Q3": 138.07,
            "原MRM_定性Q3": 110.07,
            "CAS号": "58-08-2",
            "SMILES": "CN1C=NC2=C1C(=O)N(C(=O)N2C)C",
            "InChI": "InChI=1S/C8H10N4O2/c1-10-4-9-6-5(10)7(13)12(3)8(14)11(6)2/h4H,1-3H3",
            "InChIKey": "RYYVLZVUVIJVGH-UHFFFAOYSA-N",
            "结构式文件名": "Caffeine.mol",
        },
        {
            "化合物ID": "STD002",
            "原始方法表名称": "示例-对乙酰氨基酚",
            "标准中文名": "对乙酰氨基酚",
            "英文名": "Acetaminophen",
            "分类": "示例标准品",
            "极性": "+",
            "分子式": "C8H9NO2",
            "理论单同位素分子量": 151.063329,
            "默认加合离子": "[M+H]+",
            "理论前体_m/z": 152.070605,
            "参考RT(min)": 3.85,
            "原MRM_定量Q3": 110.06,
            "原MRM_定性Q3": 93.03,
            "CAS号": "103-90-2",
            "SMILES": "CC(=O)NC1=CC=C(C=C1)O",
            "InChI": "InChI=1S/C8H9NO2/c1-6(10)9-7-2-4-8(11)5-3-7/h2-5,11H,1H3,(H,9,10)",
            "InChIKey": "RZVAJINKPMORJF-UHFFFAOYSA-N",
            "结构式文件名": "Acetaminophen.mol",
        },
    ]
    guide_rows = [
        {"字段名": "原始方法表名称", "是否必填": "推荐必填", "说明": "需与 LabSolutions 方法 Excel 中的「化合物名称」列一致，用于自动精确对齐。"},
        {"字段名": "英文名", "是否必填": "强烈推荐", "说明": "用于自动联网查询 PubChem（补全 CAS/SMILES/InChI）与 MassBank/MoNA 公库参考谱。"},
        {"字段名": "分子式", "是否必填": "推荐必填", "说明": "如 C8H10N4O2，用于理论前体 m/z 校验及 SOP 碎片子分子式验证；留空也可联网自动反查。"},
        {"字段名": "极性 / 默认加合离子", "是否必填": "推荐填写", "说明": "极性填 + 或 -；加合离子如 [M+H]+、[M-H]-、[M+NH4]+、[M+Na]+。"},
        {"字段名": "参考RT(min) / 原MRM_定量Q3", "是否必填": "可选", "说明": "无公库谱或多峰/同分异构体时，辅助自动定峰与低响应碎片白名单捞回。"},
        {"字段名": "CAS号 / SMILES / InChIKey", "是否必填": "可选", "说明": "可留空，上传后在导出弹窗「总表与 MOL 管理」中一键通过 PubChem 批量补齐。"},
    ]
    bio = io.BytesIO()
    with pd.ExcelWriter(bio, engine="openpyxl") as writer:
        pd.DataFrame(sample_rows).to_excel(writer, sheet_name="标准品总表_Master", index=False)
        pd.DataFrame(guide_rows).to_excel(writer, sheet_name="填写说明", index=False)
    return bio.getvalue()
