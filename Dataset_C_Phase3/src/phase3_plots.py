"""Grayscale plots using the Phase 2 font and plot defaults."""
import ctypes
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
import numpy as np
from scipy import stats
from definitions import FA_GROUPS
from phase3_analysis import ROOT


def fa(value):
    """Shape and reorder Unicode before Matplotlib draws Persian labels."""
    text = str(value)
    codepoints = (ctypes.c_uint32 * len(text))(*map(ord, text))
    visual = (ctypes.c_uint32 * len(text))()
    direction = ctypes.c_uint32(0x40)
    fribidi = ctypes.CDLL('libfribidi.so.0')
    fribidi.fribidi_log2vis(codepoints, len(text), ctypes.byref(direction), visual, None, None, None)
    return ''.join(chr(cp) for cp in visual if cp not in (0, 0xFEFF))


def make_plots(root, tables, samples, bootstrap, mri):
    root = Path(root)
    (root/'figures').mkdir(parents=True, exist_ok=True)
    font_manager.fontManager.addfont(str(ROOT/'assets/fonts/B-NAZANIN.TTF'))
    plt.rcParams.update({'font.family': ['B Nazanin', 'DejaVu Sans'], 'font.size': 13,
        'axes.spines.top': False, 'axes.spines.right': False, 'axes.grid': False,
        'axes.unicode_minus': False, 'svg.fonttype': 'path', 'svg.hashsalt': 'phase3'})
    def finish(fig, stem):
        fig.tight_layout(pad=1.5)
        for ext in ['png', 'svg']:
            fig.savefig(root/f'figures/p3_{stem}.{ext}', dpi=280,
                        bbox_inches='tight', facecolor='white',
                        metadata={'Date': None} if ext == 'svg' else {'Software': 'Matplotlib'})
        plt.close(fig)

    fig, axes = plt.subplots(1, 3, figsize=(10.2, 3.6), sharex=True)
    for ax, (n, sample) in zip(axes, samples.items()):
        ax.hist(sample, bins=np.linspace(19, 28, 61), density=True, color='#bbbbbb',
                edgecolor='white', linewidth=.35)
        ax.axvline(tables['02_sampling'].reference_mean.iloc[0], color='black', linestyle='--')
        ax.set_title(f'n = {n}')
        ax.set_xlabel(fa('میانگین MoCA (امتیاز)'))
    axes[0].set_ylabel(fa('چگالی (معکوس امتیاز)'))
    finish(fig, '01_sampling')

    fig, axes = plt.subplots(1, 2, figsize=(10.2, 3.7))
    boot = tables['07_bootstrap']
    for ax, row, sample, label in [
        (axes[0], boot.iloc[0], bootstrap[0], 'میانهٔ ضخامت (میلی‌متر)'),
        (axes[1], boot.iloc[2], bootstrap[1][:,1], 'تفاوت میانگین ضخامت (میلی‌متر)')]:
        ax.hist(sample, bins=32, density=True, color='#bbbbbb', edgecolor='white')
        ax.axvline(row.estimate, color='black', lw=1.2)
        for endpoint in [row.bootstrap_low, row.bootstrap_high]:
            ax.axvline(endpoint, color='#444444', ls='--', lw=1)
        ax.set_xlabel(fa(label))
        ax.set_title(fa('توزیع بازنمونه‌گیری'))
    axes[0].set_ylabel(fa('چگالی (معکوس میلی‌متر)'))
    finish(fig, '02_bootstrap')

    fig, ax = plt.subplots(figsize=(8.7, 4))
    box = ax.boxplot(list(mri.values()), patch_artist=True, showmeans=True,
                     meanprops=dict(marker='D', markerfacecolor='white', markeredgecolor='black',
                                    markersize=4), medianprops=dict(color='black'),
                     flierprops=dict(marker='o', markerfacecolor='none', markersize=3))
    for patch, gray in zip(box['boxes'], ['#bbbbbb','#eeeeee','#999999','#666666']):
        patch.set_facecolor(gray)
    ax.scatter([2]*len(mri[2]), mri[2], s=18, color='#555555', zorder=3)
    ax.set_xticks(range(1, 5), [fa(s)+f'\n(n={len(y)})'
        for s, y in zip(['طبیعی','غیر MCI','MCI','دمانس'], mri.values())])
    ax.set(ylabel=fa('ضخامت انتورینال (میلی‌متر)'), xlabel=fa('وضعیت شناختی ثبت‌شده در UDS'),
           title=fa('توزیع ضخامت در چهار گروه شناختی'))
    finish(fig, '03_groups')

    fig, axes = plt.subplots(2, 2, figsize=(9, 5.7))
    for ax, (g, y) in zip(axes.flat, mri.items()):
        observed = np.sort((y-y.mean()) / y.std(ddof=1))
        expected = stats.norm.ppf((np.arange(1, len(y)+1)-.5)/len(y))
        bounds = [min(observed.min(), expected.min()), max(observed.max(), expected.max())]
        ax.plot(bounds, bounds, color='black', ls='--', lw=.8)
        ax.scatter(expected, observed, s=12, facecolors='none', edgecolors='#555555', linewidths=.6)
        ax.set(title=fa(f'{FA_GROUPS[g]}، {len(y)} نفر'),
               xlabel=fa('چندک نرمال استاندارد'), ylabel=fa('ضخامت استانداردشده'))
    finish(fig, '04_qq')
