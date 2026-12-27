"""Plotly 차트 생성 모듈 (기존 이중축 차트 유지 + 피어 산점도 추가)."""

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from config import METRICS

PEER_PALETTE = [
    "#4f46e5", "#dc2626", "#059669", "#d97706", "#0891b2",
    "#7c3aed", "#db2777", "#475569", "#65a30d", "#ea580c",
]

def create_financial_chart(series_data, labels, selected_metric_keys, scale_factor, scale_name):
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    
    colors = {
        'revenue': '#1d4ed8',
        'gross_profit': '#059669',
        'operating_income': '#dc2626',
        'depreciation': '#6b7280',
        'amortization': '#9ca3af',
        'ebitda': '#6366f1',
        'net_income': '#7c3aed',
        
        'total_assets': '#2563eb',
        'total_liabilities': '#4b5563',
        'total_equity': '#047857',
        'cash': '#0891b2',
        'total_debt': '#e11d48',
        'inventories': '#d97706',
        
        'gross_margin': '#059669',
        'operating_margin': '#d97706',
        'net_margin': '#db2777',
        'debt_to_equity': '#dc2626',
        'debt_to_asset': '#e11d48',
        'roe': '#7c3aed',
        'roa': '#0891b2'
    }
    
    for key in selected_metric_keys:
        m = next((item for item in METRICS if item.key == key), None)
        if not m or m.is_ratio:
            continue
            
        y_data = [series_data.get(label, {}).get(key, 0.0) for label in labels]
        scaled_y_data = [v / scale_factor for v in y_data]
        
        fig.add_trace(
            go.Bar(
                x=labels,
                y=scaled_y_data,
                name=m.label,
                marker_color=colors.get(key, '#3b82f6'),
                text=[f"{v:,.0f}" if v != 0.0 else "" for v in scaled_y_data],
                textposition="outside",
                textfont=dict(color='#0f172a', size=9),
                hovertemplate="%{x}<br>%{customdata}: <b>%{y:,.1f} " + scale_name + "</b><extra></extra>",
                customdata=[m.label] * len(labels)
            ),
            secondary_y=False
        )
        
    for key in selected_metric_keys:
        m = next((item for item in METRICS if item.key == key), None)
        if not m or not m.is_ratio:
            continue
            
        y_data = [series_data.get(label, {}).get(key, 0.0) for label in labels]
        
        fig.add_trace(
            go.Scatter(
                x=labels,
                y=y_data,
                name=m.label,
                mode='lines+markers+text',
                text=[f"{v:.1f}%" if v != 0.0 else "" for v in y_data],
                textposition="top center",
                line=dict(color=colors.get(key, '#d97706'), width=3),
                marker=dict(size=8, symbol='circle'),
                textfont=dict(color='#0f172a', size=10),
                hovertemplate="%{x}<br>%{customdata}: <b>%{y:.1f}%</b><extra></extra>",
                customdata=[m.label] * len(labels)
            ),
            secondary_y=True
        )
        
    fig.update_layout(
        paper_bgcolor='rgba(0,0,0,0)',
        plot_bgcolor='rgba(0,0,0,0)',
        font=dict(family="'Outfit', 'Noto Sans KR', sans-serif", color='#1e293b'),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.05,
            xanchor="right",
            x=1,
            bgcolor='rgba(255,255,255,0.8)',
            bordercolor='#e2e8f0',
            borderwidth=1
        ),
        margin=dict(l=20, r=20, t=60, b=20),
        hovermode="x unified",
        bargap=0.25,
        bargroupgap=0.03
    )
    
    fig.update_xaxes(
        showgrid=False,
        linecolor='#cbd5e1',
        tickfont=dict(size=11, color='#64748b')
    )
    
    fig.update_yaxes(
        title_text=f"금액 ({scale_name})",
        secondary_y=False,
        showgrid=True,
        gridcolor='#f1f5f9',
        linecolor='#cbd5e1',
        tickfont=dict(size=11, color='#64748b'),
        zeroline=True,
        zerolinecolor='#cbd5e1'
    )
    
    fig.update_yaxes(
        title_text="비율 (%)",
        secondary_y=True,
        showgrid=False,
        tickfont=dict(size=11, color='#64748b'),
        zeroline=False
    )
    
    return fig

def create_valuation_chart(df_prices, valuation_records):
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    
    # 1. 일별 종가선 추가
    fig.add_trace(
        go.Scatter(
            x=df_prices.index,
            y=df_prices['Close'],
            name="일별 종가 (주가)",
            line=dict(color='#2563eb', width=2),
            hovertemplate="%{x}<br>종가: <b>%{y:,.0f} 원</b><extra></extra>"
        ),
        secondary_y=False
    )
    
    q_dates = [r['date'] for r in valuation_records]
    q_pers = [r['per'] for r in valuation_records]
    q_pbrs = [r['pbr'] for r in valuation_records]
    
    bar_width_ms = 20 * 24 * 60 * 60 * 1000
    
    # 2. 분기별 PER 막대 추가
    fig.add_trace(
        go.Bar(
            x=q_dates,
            y=q_pers,
            name="분기별 PER (배)",
            marker_color='#fbbf24',
            width=bar_width_ms,
            text=[f"{v:.1f}배" if v > 0 else "" for v in q_pers],
            textposition="outside",
            textfont=dict(color='#0f172a', size=9),
            hovertemplate="%{x}<br>PER: <b>%{y:.2f} 배</b><extra></extra>"
        ),
        secondary_y=True
    )
    
    # 3. 분기별 PBR 막대 추가
    fig.add_trace(
        go.Bar(
            x=q_dates,
            y=q_pbrs,
            name="분기별 PBR (배)",
            marker_color='#10b981',
            width=bar_width_ms,
            text=[f"{v:.1f}배" if v > 0 else "" for v in q_pbrs],
            textposition="outside",
            textfont=dict(color='#0f172a', size=9),
            hovertemplate="%{x}<br>PBR: <b>%{y:.2f} 배</b><extra></extra>"
        ),
        secondary_y=True
    )
    
    fig.update_layout(
        paper_bgcolor='rgba(0,0,0,0)',
        plot_bgcolor='rgba(0,0,0,0)',
        font=dict(family="'Outfit', 'Noto Sans KR', sans-serif", color='#1e293b'),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.05,
            xanchor="right",
            x=1,
            bgcolor='rgba(255,255,255,0.8)',
            bordercolor='#e2e8f0',
            borderwidth=1
        ),
        margin=dict(l=20, r=20, t=60, b=20),
        hovermode="x unified",
        barmode='group'
    )
    
    fig.update_xaxes(
        showgrid=False,
        linecolor='#cbd5e1',
        tickfont=dict(size=11, color='#64748b')
    )
    
    fig.update_yaxes(
        title_text="주가 (원)",
        secondary_y=False,
        showgrid=True,
        gridcolor='#f1f5f9',
        linecolor='#cbd5e1',
        tickfont=dict(size=11, color='#64748b'),
        zeroline=True,
        zerolinecolor='#cbd5e1'
    )
    
    fig.update_yaxes(
        title_text="배수 (배)",
        secondary_y=True,
        showgrid=False,
        tickfont=dict(size=11, color='#64748b'),
        zeroline=False
    )
    
    return fig

# 14-2. 피어 비교 산점도 (신규)
def create_peer_scatter(df, x_col, y_col, name_col="종목명", size_col=None,
                        x_title=None, y_title=None, title=None):
    """다중 종목 산점도. 기업별 trace로 그려 범례 대신 텍스트 라벨을 표시한다."""
    fig = go.Figure()
    if df is None or df.empty:
        fig.update_layout(
            title=title,
            paper_bgcolor='rgba(0,0,0,0)',
            plot_bgcolor='rgba(0,0,0,0)',
            height=380,
        )
        return fig

    plot_df = df.copy()
    plot_df[x_col] = pd.to_numeric(plot_df[x_col], errors="coerce")
    plot_df[y_col] = pd.to_numeric(plot_df[y_col], errors="coerce")

    sizes = None
    if size_col and size_col in plot_df.columns:
        mcap = pd.to_numeric(plot_df[size_col], errors="coerce").fillna(0.0)
        max_mcap = float(mcap.max()) if len(mcap) else 0.0
        if max_mcap > 0:
            sizes = [18.0 + 42.0 * ((max(v, 0.0) / max_mcap) ** 0.5) for v in mcap]
    if sizes is None:
        sizes = [26.0] * len(plot_df)

    for i, (_, row) in enumerate(plot_df.iterrows()):
        x_val = row[x_col]
        y_val = row[y_col]
        name = str(row.get(name_col, ""))
        if pd.isna(x_val) or pd.isna(y_val):
            continue

        hover_lines = [f"<b>{name}</b>", f"{x_title or x_col}: %{{x:,.2f}}", f"{y_title or y_col}: %{{y:,.2f}}"]
        if size_col and size_col in plot_df.columns and pd.notna(row.get(size_col)):
            hover_lines.append(f"시가총액: {row[size_col] / 1e8:,.0f}억 원")
        hover = "<br>".join(hover_lines) + "<extra></extra>"

        fig.add_trace(
            go.Scatter(
                x=[float(x_val)],
                y=[float(y_val)],
                mode="markers+text",
                name=name,
                text=[name],
                textposition="top center",
                textfont=dict(color='#0f172a', size=11),
                marker=dict(
                    size=float(sizes[i]),
                    color=PEER_PALETTE[i % len(PEER_PALETTE)],
                    opacity=0.8,
                    line=dict(width=1, color='#ffffff'),
                ),
                hovertemplate=hover,
                showlegend=False,
            )
        )

    fig.update_layout(
        title=dict(text=title, font=dict(size=15, color='#0f172a'), x=0.01),
        paper_bgcolor='rgba(0,0,0,0)',
        plot_bgcolor='rgba(0,0,0,0)',
        font=dict(family="'Outfit', 'Noto Sans KR', sans-serif", color='#1e293b'),
        margin=dict(l=20, r=20, t=55, b=20),
        height=380,
    )
    fig.update_xaxes(
        title_text=x_title or x_col,
        showgrid=True,
        gridcolor='#f1f5f9',
        linecolor='#cbd5e1',
        tickfont=dict(size=11, color='#64748b'),
        zeroline=True,
        zerolinecolor='#cbd5e1',
    )
    fig.update_yaxes(
        title_text=y_title or y_col,
        showgrid=True,
        gridcolor='#f1f5f9',
        linecolor='#cbd5e1',
        tickfont=dict(size=11, color='#64748b'),
        zeroline=True,
        zerolinecolor='#cbd5e1',
    )
    return fig
