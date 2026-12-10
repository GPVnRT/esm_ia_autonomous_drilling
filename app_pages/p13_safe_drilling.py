"""Page 13 – Volve safe drilling (geomechanics), from the Volve_streamlit_app_share app.

Reads the clean 1 m dataset data/drilling/volve_geomechanics_1m.csv (written by the notebook
01_Volve_safe_drilling_geomechanics.ipynb, section 8, not included), lets you pick a well and a bit depth,
and shows the status card + the composite well plot.
"""
import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from common import DRILLING_CSV  # noqa: E402

STATUS_COLORS = {'Safe': '#2a9d8f', 'Caution': '#e9c46a', 'Unsafe': '#e76f51', 'No data': '#e5e5e5'}
ENLARGEMENT_MM = 25.4   # same threshold as the notebook (caliper - bit > 1 inch)


@st.cache_data
def load_data(path: str) -> pd.DataFrame:
    df = pd.read_csv(path)
    df['RISK'] = df['RISK'].fillna('')
    df['STATUS'] = df['STATUS'].fillna('No data')
    df['ENLARGED'] = df['ENLARGED'].astype(str).str.lower().eq('true')
    return df


# ---------------------------------------------------------------- status at a bit depth (notebook §5.3)
def status_at(df, bit_depth, window=30):
    """Card (pd.Series) + figure of the last `window` metres above the bit."""
    d = df[(df['MD'] <= bit_depth) & (df['MD'] > bit_depth - window)]
    now = df.iloc[(df['MD'] - bit_depth).abs().argmin()]
    r = lambda v, n: None if pd.isna(v) else round(float(v), n)  # noqa: E731
    card = pd.Series({
        'well': now['well'], 'bit depth MD (m)': now['MD'], 'TVD (m)': r(now['TVD'], 1),
        'UCS (MPa)': r(now['UCS'], 1), 'MSE (MPa)': r(now['MSE'], 1),
        'efficiency (%)': r(now['EFFICIENCY'], 1),
        'mud used (g/cm3)': r(now['MUD_USED'], 3),
        'window low (g/cm3)': r(now['MW_LOW'], 3), 'window high (g/cm3)': r(now['MW_HIGH'], 3),
        'status': now['STATUS'], 'risk': now['RISK'] or '-'})

    fig, ax = plt.subplots(1, 2, figsize=(10, 4), sharey=True)
    ax[0].fill_betweenx(d['MD'], d['MW_LOW'], d['MW_HIGH'], color='green', alpha=0.15, label='safe window')
    ax[0].plot(d['MUD_USED'], d['MD'], c='navy', lw=2, label='mud used')
    ax[0].set_xlabel('g/cm3'); ax[0].set_title('Mud window'); ax[0].legend(fontsize=7)
    ax[1].plot(d['UCS'], d['MD'], c='brown', label='UCS')
    ax[1].plot(d['MSE'], d['MD'], c='grey', label='MSE')
    if (d[['UCS', 'MSE']] > 0).any().any():
        ax[1].set_xscale('log')
    ax[1].legend(fontsize=7); ax[1].set_title('Strength vs energy'); ax[1].set_xlabel('MPa')
    ax[0].invert_yaxis(); ax[0].set_ylabel('MD (m)')
    for a in ax:
        a.grid(alpha=0.3)
    fig.suptitle(f"{now['well']} @ {now['MD']:.0f} m  ->  {now['STATUS'].upper()}",
                 color=STATUS_COLORS.get(now['STATUS'], 'black'), fontsize=14, fontweight='bold')
    fig.tight_layout()
    return card, fig


# ---------------------------------------------------------------- composite well plot (notebook §4)
def plot_well(df, top=None, base=None, bit_depth=None):
    d = df.copy()
    if top is not None:
        d = d[(d['MD'] >= top) & (d['MD'] <= base)]
    fig, ax = plt.subplots(1, 7, figsize=(18, 11), sharey=True,
                           gridspec_kw={'width_ratios': [1, 1, 1, 1.4, 1.8, 1, 0.4]})
    y = d['MD']
    ax[0].plot(d['GR'], y, c='green', lw=0.6); ax[0].set_xlabel('GR (gAPI)')
    ax[1].plot(d['ROP'], y, c='black', lw=0.6); ax[1].set_xlabel('ROP (m/h)')
    ax[2].plot(d['WOB'], y, c='tab:orange', lw=0.6, label='WOB (t)')
    ax[2].plot(d['RPM'] / 10, y, c='tab:blue', lw=0.6, label='RPM / 10'); ax[2].legend(fontsize=7, loc='lower right')
    ax[3].plot(d['MSE'], y, c='grey', lw=0.6, label='MSE')
    ax[3].plot(d['UCS'], y, c='brown', lw=0.9, label='UCS (sonic)')
    ax[3].set_xscale('log'); ax[3].set_xlim(5, 3000); ax[3].set_xlabel('MPa'); ax[3].legend(fontsize=7)
    a = ax[4]
    a.fill_betweenx(y, d['MW_LOW'], d['MW_HIGH'], color='green', alpha=0.15, label='safe window')
    a.plot(d['PP_SG'], y, c='tab:blue', lw=1, label='pore pressure')
    a.plot(d['COLLAPSE_SG'], y, c='purple', lw=0.6, ls='--', label='collapse')
    a.plot(d['FG_SG'], y, c='red', lw=1, label='fracture gradient')
    a.plot(d['SV_SG'], y, c='black', lw=1, label='overburden')
    a.plot(d['MUD_USED'], y, c='navy', lw=1.8, label='mud used (ECD)')
    a.set_xlim(0.8, 2.4); a.set_xlabel('Equivalent mud weight (g/cm3)'); a.legend(fontsize=7, loc='lower left')
    ax[5].plot(d['ENLARGEMENT_MM'], y, c='black', lw=0.6)
    ax[5].fill_betweenx(y, ENLARGEMENT_MM, d['ENLARGEMENT_MM'], where=d['ENLARGED'], color='red', alpha=0.5)
    ax[5].axvline(ENLARGEMENT_MM, c='red', ls=':'); ax[5].set_xlim(-30, 120); ax[5].set_xlabel('Caliper - bit (mm)')
    for status, color in STATUS_COLORS.items():
        ax[6].fill_betweenx(y, 0, 1, where=d['STATUS'] == status, color=color, step='mid', label=status)
    ax[6].set_xticks([]); ax[6].set_xlabel('Status')
    ax[6].legend(fontsize=7, loc='upper center', bbox_to_anchor=(0.5, -0.04))
    if bit_depth is not None:
        for a in ax:
            a.axhline(bit_depth, c='magenta', lw=1.5, ls='-')
        ax[0].annotate('bit', (0.02, bit_depth), xycoords=('axes fraction', 'data'),
                       color='magenta', fontsize=9, va='bottom')
    ax[0].invert_yaxis(); ax[0].set_ylabel('Measured depth (m)')
    for a in ax[:6]:
        a.grid(alpha=0.3); a.xaxis.set_label_position('top'); a.xaxis.tick_top()
    ax[6].xaxis.set_label_position('top')
    fig.suptitle(f"Well 15/9-{d['well'].iloc[0]}", y=0.995, fontsize=14)
    fig.tight_layout()
    return fig


# ---------------------------------------------------------------- UI
st.title('Safe and efficient drilling (geomechanics)')
st.caption('Teaching geomechanical model from 01_Volve_safe_drilling_geomechanics.ipynb · Equinor Volve open data '
           '(real-time drilling depth logs). Values are indicative, not for operational decisions.')

if not DRILLING_CSV.exists():
    st.error('`data/drilling/volve_geomechanics_1m.csv` not found.')
    st.stop()
df_all = load_data(str(DRILLING_CSV))

with st.sidebar:
    st.header('Drilling controls')
    well_names = sorted(df_all['well'].unique())
    well = st.selectbox('Well', well_names, index=well_names.index('F-15S') if 'F-15S' in well_names else 0,
                        key='drill_well')
    df = df_all[df_all['well'] == well].sort_values('MD').reset_index(drop=True)
    md_min, md_max = int(df['MD'].min()), int(df['MD'].max())

    # Default bit depth: middle of the interval with a sonic UCS + a status (else the bottom of the well)
    has_ucs = df.loc[df['UCS'].notna() & (df['STATUS'] != 'No data'), 'MD']
    default_bit = int(has_ucs.iloc[len(has_ucs) // 2]) if len(has_ucs) else md_max
    bit_depth = st.slider('Bit depth MD (m)', md_min, md_max, default_bit, step=1, key=f'drill_bit_{well}')
    window = st.slider('Trend window above the bit (m)', 10, 200, 30, step=10, key='drill_window')

    st.divider()
    st.subheader('Well plot interval')
    full = st.checkbox('Whole well', value=False, key='drill_full')
    if full:
        top, base = md_min, md_max
    else:
        top, base = st.slider('MD interval (m)', md_min, md_max,
                              (max(md_min, bit_depth - 400), min(md_max, bit_depth + 200)), step=10,
                              key=f'drill_interval_{well}_{bit_depth}')
    if len(has_ucs) == 0:
        st.info('This well has no sonic log: no UCS, so no collapse limit or efficiency. '
                'The status only checks pore pressure and fracture gradient. '
                'Wells with a sonic: F-14, F-15, F-15S.')

# ---------------- status card
card, fig_status = status_at(df, bit_depth, window)
status = card['status']
color = STATUS_COLORS.get(status, '#e5e5e5')
st.markdown(
    f"<div style='background:{color};padding:14px 20px;border-radius:8px;font-size:22px;"
    f"font-weight:700;color:#1d1d1d'>{card['well']} @ {card['bit depth MD (m)']:.0f} m MD → "
    f"{status.upper()}"
    f"{'' if card['risk'] == '-' else ' · risk: ' + card['risk']}</div>",
    unsafe_allow_html=True)
st.write('')

fmt = lambda v, unit='': '–' if v is None else f'{v}{unit}'  # noqa: E731
c = st.columns(5)
c[0].metric('TVD', fmt(card['TVD (m)'], ' m'))
c[1].metric('UCS', fmt(card['UCS (MPa)'], ' MPa'))
c[2].metric('MSE', fmt(card['MSE (MPa)'], ' MPa'))
c[3].metric('Efficiency (UCS/MSE)', fmt(card['efficiency (%)'], ' %'))
c[4].metric('Risk', card['risk'])
c = st.columns(5)
c[0].metric('Mud used (ECD)', fmt(card['mud used (g/cm3)'], ' g/cm³'))
c[1].metric('Window low', fmt(card['window low (g/cm3)'], ' g/cm³'))
c[2].metric('Window high', fmt(card['window high (g/cm3)'], ' g/cm³'))
lo, hi, mud = card['window low (g/cm3)'], card['window high (g/cm3)'], card['mud used (g/cm3)']
c[3].metric('Margin to low', '–' if None in (lo, mud) else f'{mud - lo:+.3f} g/cm³')
c[4].metric('Margin to high', '–' if None in (hi, mud) else f'{hi - mud:+.3f} g/cm³')

left, right = st.columns([2, 1])
with left:
    st.pyplot(fig_status)
    plt.close(fig_status)
with right:
    st.dataframe(card.astype(str).rename('value'), width='stretch')

# ---------------- composite well plot
st.subheader('Composite well plot')
fig_well = plot_well(df, top, base, bit_depth=bit_depth)
st.pyplot(fig_well)
plt.close(fig_well)
st.caption('MSE uses surface torque, so it is overestimated in these deviated wells: use efficiency as a '
           'relative indicator. Pore pressure is assumed hydrostatic; collapse model = vertical well.')
