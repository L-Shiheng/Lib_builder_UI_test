"""Interactive Plotly charts optimized for the single-screen Shimadzu-style four-quadrant workstation."""

from __future__ import annotations

from typing import Dict, List, Optional

import numpy as np
import plotly.graph_objects as go

from core.mzml_parser import CandidatePeak, PrecursorTrace
from core.public_db import ReferenceSpectrum
from core.spectrum_cleaner import CleanedPeakRow

CE_COLORS = ["#1F4E78", "#16A34A", "#D97706", "#DC2626", "#7C3AED", "#0891B2"]


def build_multice_chromatogram_fig(
    ce_traces: Dict[float, PrecursorTrace],
    candidates: List[CandidatePeak],
    selected_peak_id: Optional[int],
    active_scan_rt: Optional[float] = None,
    ref_rt: Optional[float] = None,
    rt_start: Optional[float] = None,
    rt_end: Optional[float] = None,
    height: int = 216,
) -> go.Figure:
    """Plot compact overlaid TIC chromatograms across all uploaded CEs with candidate peaks and Ref RT markers."""
    fig = go.Figure()

    for idx, (ce, tr) in enumerate(sorted(ce_traces.items())):
        if len(tr.rt_array) == 0:
            continue
        mask = np.ones(len(tr.rt_array), dtype=bool)
        if rt_start is not None:
            mask &= tr.rt_array >= rt_start - 0.1
        if rt_end is not None:
            mask &= tr.rt_array <= rt_end + 0.1
        rts = tr.rt_array[mask]
        tics = tr.tic_array[mask]
        color = CE_COLORS[idx % len(CE_COLORS)]
        fig.add_trace(
            go.Scatter(
                x=rts,
                y=tics,
                mode="lines",
                name=f"CE{ce:g}",
                line=dict(color=color, width=1.7),
                hovertemplate="<b>%{fullData.name}</b> | RT: %{x:.3f}m | TIC: %{y:,.0f}<extra></extra>",
            )
        )

    if ref_rt is not None:
        fig.add_vline(
            x=ref_rt,
            line_dash="dot",
            line_color="#64748B",
            line_width=1.4,
            annotation_text=f"参考RT {ref_rt:.2f}m",
            annotation_position="top right",
            annotation_font=dict(size=10, color="#475569"),
        )

    for cand in candidates:
        is_sel = cand.peak_id == selected_peak_id
        fig.add_trace(
            go.Scatter(
                x=[cand.apex_rt],
                y=[cand.max_tic],
                mode="markers+text",
                name=f"P{cand.peak_id}",
                text=[f"★P{cand.peak_id}" if is_sel else f"P{cand.peak_id}"],
                textposition="top center",
                textfont=dict(size=10, color="#DC2626" if is_sel else "#64748B"),
                marker=dict(
                    size=10 if is_sel else 7,
                    color="#DC2626" if is_sel else "#94A3B8",
                    symbol="triangle-down",
                ),
                showlegend=False,
                hovertemplate=f"<b>Peak {cand.peak_id}</b><br>Apex RT: {cand.apex_rt:.3f}m<br>Max TIC: {cand.max_tic:,.0f}<extra></extra>",
            )
        )

    if active_scan_rt is not None:
        fig.add_vline(
            x=active_scan_rt,
            line_dash="solid",
            line_color="rgba(220, 38, 38, 0.55)",
            line_width=1.4,
        )

    fig.update_layout(
        xaxis=dict(title=dict(text="RT (min)", font=dict(size=11)), tickfont=dict(size=10), showgrid=True, gridcolor="#F1F5F9"),
        yaxis=dict(title=dict(text="TIC", font=dict(size=11)), tickfont=dict(size=10), showgrid=True, gridcolor="#F1F5F9", rangemode="tozero"),
        height=height,
        margin=dict(l=46, r=10, t=24, b=30),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.01,
            xanchor="right",
            x=1.0,
            font=dict(size=10),
            bgcolor="rgba(255,255,255,0.6)",
        ),
        template="plotly_white",
        hovermode="x unified",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="#FFFFFF",
    )
    return fig


def _add_stick_trace(
    fig: go.Figure,
    mzs: List[float],
    ys: List[float],
    hover_texts: List[str],
    name: str,
    color: str,
    width: float = 2.0,
    dash: str = "solid",
    annotate_top: int = 0,
    top_sign: int = 1,
    star_indices: Optional[set] = None,
) -> None:
    if not mzs:
        return
    xs: List[Optional[float]] = []
    y_seg: List[Optional[float]] = []
    for m, y in zip(mzs, ys):
        xs.extend([m, m, None])
        y_seg.extend([0.0, y, None])

    fig.add_trace(
        go.Scatter(
            x=xs,
            y=y_seg,
            mode="lines",
            name=name,
            line=dict(color=color, width=width, dash=dash),
            hoverinfo="skip",
        )
    )
    labels = [""] * len(mzs)
    if annotate_top > 0:
        order = np.argsort([abs(v) for v in ys])[::-1][:annotate_top]
        for idx in order:
            star = "★" if (star_indices and idx in star_indices) else ""
            labels[idx] = f"{star}{mzs[idx]:.4f}"

    fig.add_trace(
        go.Scatter(
            x=mzs,
            y=ys,
            mode="markers+text" if annotate_top > 0 else "markers",
            text=labels if annotate_top > 0 else None,
            textposition="top center" if top_sign > 0 else "bottom center",
            textfont=dict(size=10, color=color),
            marker=dict(size=4.5, color=color, opacity=0.88),
            showlegend=False,
            hovertext=hover_texts,
            hoverinfo="text",
        )
    )


def build_mirror_plot_fig(
    cleaned_rows: List[CleanedPeakRow],
    ref_spectrum: Optional[ReferenceSpectrum],
    cosine: float = 0.0,
    entropy: float = 0.0,
    show_dropped: bool = True,
    mrm_q3_quant: Optional[float] = None,
    mrm_q3_qual: Optional[float] = None,
    precursor_mz: Optional[float] = None,
    ce: float = 0.0,
    height: int = 318,
) -> go.Figure:
    """
    Build compact workstation Mirror Plot:
      Top (+0..+100%): Measured MS/MS peaks color-coded by cleaning tag.
      Bottom (-0..-100%): Public Reference MS/MS spectrum (matched in orange, unmatched in gray), or MRM Q3 reference bars.
    """
    fig = go.Figure()

    kept_max = max((r.raw_intensity for r in cleaned_rows if r.keep), default=0.0)
    all_max = max((r.raw_intensity for r in cleaned_rows), default=1.0)
    scale_denom = kept_max if kept_max > 0 else (all_max if all_max > 0 else 1.0)

    db_mzs, db_ys, db_h, db_stars = [], [], [], set()
    prec_mzs, prec_ys, prec_h = [], [], []
    sop_mzs, sop_ys, sop_h = [], [], []
    drop_mzs, drop_ys, drop_h = [], [], []

    for r in cleaned_rows:
        y_pct = min((r.raw_intensity / scale_denom) * 100.0, 105.0)
        hover = (
            f"<b>实测 m/z: {r.measured_mz:.4f}</b>"
            + (f" → 导出: {r.output_mz:.4f}" if abs(r.output_mz - r.measured_mz) > 1e-5 else "")
            + f"<br>相对强度: {y_pct:.1f}% | 原始响应: {r.raw_intensity:,.0f} | 归一化: {r.norm_intensity_1e7:,}"
            + f"<br>状态: {'✅ 入库' if r.keep else '✖ 已剔除'} [{r.tag}]"
            + f"<br>子分子式: {r.subformula or '—'}"
            + (f" ({r.subformula_err_ppm:+.1f} ppm)" if r.subformula_err_ppm is not None else "")
            + (f"<br>公库参考: {r.pub_ref_mz:.4f} ({r.pub_err_ppm:+.1f} ppm)" if r.pub_ref_mz is not None else "")
        )
        if not r.keep:
            drop_mzs.append(r.output_mz)
            drop_ys.append(y_pct)
            drop_h.append(hover)
        elif r.is_precursor:
            prec_mzs.append(r.output_mz)
            prec_ys.append(y_pct)
            prec_h.append(hover)
        elif r.pub_matched or r.mrm_matched:
            if "低响应捞回" in r.tag:
                db_stars.add(len(db_mzs))
            db_mzs.append(r.output_mz)
            db_ys.append(y_pct)
            db_h.append(hover)
        else:
            sop_mzs.append(r.output_mz)
            sop_ys.append(y_pct)
            sop_h.append(hover)

    if show_dropped and drop_mzs:
        _add_stick_trace(
            fig, drop_mzs, drop_ys, drop_h,
            name="剔除杂峰", color="rgba(148, 163, 184, 0.65)", width=1.3, dash="dot",
            annotate_top=0, top_sign=1,
        )
    if sop_mzs:
        _add_stick_trace(
            fig, sop_mzs, sop_ys, sop_h,
            name="SOP保留", color="#0284C7", width=2.1,
            annotate_top=5, top_sign=1,
        )
    if prec_mzs:
        _add_stick_trace(
            fig, prec_mzs, prec_ys, prec_h,
            name="母离子", color="#7C3AED", width=2.3,
            annotate_top=2, top_sign=1,
        )
    if db_mzs:
        _add_stick_trace(
            fig, db_mzs, db_ys, db_h,
            name="公库/MRM命中(★捞回)", color="#15803D", width=2.4,
            annotate_top=8, top_sign=1, star_indices=db_stars,
        )

    if ref_spectrum is not None and len(ref_spectrum.mzs) > 0:
        kept_mzs_arr = np.array([r.measured_mz for r in cleaned_rows if r.keep], dtype=np.float64)
        rm_hit, ry_hit, rh_hit = [], [], []
        rm_miss, ry_miss, rh_miss = [], [], []

        for rm, ri in zip(ref_spectrum.mzs, ref_spectrum.intensities):
            rm_f = float(rm)
            ri_f = float(ri)
            tol = max(rm_f * 15e-6, 0.008)
            is_hit = len(kept_mzs_arr) > 0 and float(np.min(np.abs(kept_mzs_arr - rm_f))) <= tol
            h_txt = f"<b>公库 {ref_spectrum.source} ({ref_spectrum.accession})</b><br>m/z: {rm_f:.4f}<br>相对强度: {ri_f:.1f}%"
            if is_hit:
                rm_hit.append(rm_f)
                ry_hit.append(-ri_f)
                rh_hit.append(h_txt + "<br>状态: 🟢 已匹配")
            else:
                rm_miss.append(rm_f)
                ry_miss.append(-ri_f)
                rh_miss.append(h_txt + "<br>状态: 未检出/未入库")

        if rm_miss:
            _add_stick_trace(
                fig, rm_miss, ry_miss, rh_miss,
                name="公库未中", color="rgba(156, 163, 175, 0.7)", width=1.5,
                annotate_top=3, top_sign=-1,
            )
        if rm_hit:
            _add_stick_trace(
                fig, rm_hit, ry_hit, rh_hit,
                name="公库匹配", color="#EA580C", width=2.3,
                annotate_top=8, top_sign=-1,
            )
        title_str = (
            f"CE {ce:g} vs {ref_spectrum.source} ({ref_spectrum.accession}, CE:{ref_spectrum.collision_energy_str or '?'}) "
            f"— Cos: {cosine:.3f} | Ent: {entropy:.3f}"
        )
        y_range = [-116, 118]
    else:
        mrm_x, mrm_y, mrm_h = [], [], []
        if mrm_q3_quant is not None:
            mrm_x.append(mrm_q3_quant)
            mrm_y.append(-80.0)
            mrm_h.append(f"原总表 MRM 定量 Q3: {mrm_q3_quant:.2f}")
        if mrm_q3_qual is not None:
            mrm_x.append(mrm_q3_qual)
            mrm_y.append(-55.0)
            mrm_h.append(f"原总表 MRM 定性 Q3: {mrm_q3_qual:.2f}")
        if mrm_x:
            _add_stick_trace(
                fig, mrm_x, mrm_y, mrm_h,
                name="总表MRM特征子离子", color="#EA580C", width=2.4, dash="dash",
                annotate_top=2, top_sign=-1,
            )
            y_range = [-105, 118]
        else:
            y_range = [-8, 118]
        title_str = f"CE {ce:g} eV 实测 MS/MS — 暂无公库谱（已启用子分子式与 MRM 辅助校验）"

    fig.add_hline(y=0, line_color="#334155", line_width=1.2)
    if precursor_mz is not None:
        fig.add_vline(
            x=precursor_mz,
            line_dash="dot",
            line_color="rgba(124, 58, 237, 0.45)",
            annotation_text=f"母离子 {precursor_mz:.4f}",
            annotation_position="top left",
            annotation_font=dict(size=10, color="#6D28D9"),
        )

    fig.update_layout(
        title=dict(text=title_str, font=dict(size=12, color="#1E293B"), x=0.01, y=0.98),
        xaxis=dict(title=dict(text="m/z", font=dict(size=11)), tickfont=dict(size=10), showgrid=True, gridcolor="#F1F5F9"),
        yaxis=dict(
            title=dict(text="相对强度 (%) [上:实测 / 下:公库]", font=dict(size=10)),
            tickfont=dict(size=10),
            range=y_range,
            zeroline=True,
            showgrid=True,
            gridcolor="#F1F5F9",
        ),
        height=height,
        margin=dict(l=48, r=10, t=30, b=32),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.01,
            xanchor="right",
            x=1.0,
            font=dict(size=9.5),
            bgcolor="rgba(255,255,255,0.6)",
        ),
        template="plotly_white",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="#FFFFFF",
    )
    return fig
