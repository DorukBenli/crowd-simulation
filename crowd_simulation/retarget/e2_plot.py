"""Regenerate the aggregate E2 stability figure without requiring device histories."""
import json
from pathlib import Path
import tempfile
import os

from .e2_run import EXP


def main():
    with tempfile.TemporaryDirectory() as cache:
        os.environ['MPLCONFIGDIR'] = cache
        import matplotlib
        matplotlib.use('Agg')
        from matplotlib import pyplot as plt
        matplotlib.rcParams.update({'font.size': 10, 'svg.hashsalt': 'e2-2016', 'svg.fonttype': 'none'})
        results = EXP / 'results'
        data = json.loads((results / 'e2.json').read_text(encoding='utf-8'))
        fig, axes = plt.subplots(2, 2, figsize=(10.8, 6.5), sharex=True, sharey='row')
        fig.subplots_adjust(top=.86, left=.092, bottom=.16, right=.96, wspace=.15, hspace=.25)
        blue, teal, orange = '#244787', '#007760', '#b74717'
        for col, arm in enumerate('AB'):
            top, bottom = axes[:, col]
            folds = sorted([f for f in data['folds'] if f['train_arm'] == arm], key=lambda f: f['k'])
            x = [f['k'] for f in folds]
            top.set_title(f"Train on {arm}, evaluate on {folds[0]['test_arm']}", loc='left', pad=11)
            for axis in (top, bottom):
                axis.spines[['top', 'right', 'left']].set_visible(False)
                axis.spines['bottom'].set_color('#b2bcc3')
                axis.grid(axis='y', color='#e4e8eb')
                axis.set_axisbelow(True)
                axis.tick_params(length=0, pad=6)
                axis.set_xlim(2.8, 5.2)
            for key, color, label, mark in [
                ('multi_segment_coverage', blue, 'Coordinated stays', 'o'),
                ('full_sequence_coverage', teal, 'Complete episodes', 's')]:
                points = [f['groups']['metrics'][key] * 100 for f in folds]
                low, high = zip(*(f['groups']['intervals'][key] for f in folds))
                errors = [[p - 100 * v for p, v in zip(points, low)],
                          [100 * v - p for p, v in zip(points, high)]]
                top.errorbar(x, points, yerr=errors, marker=mark, color=color, lw=1.6,
                             markersize=5, capsize=4, label=label)
            top.set_ylim(85, 96)
            top.set_yticks([86, 88, 90, 92, 94, 96])
            bottom.axhline(1, color='#555555', ls='--', lw=1.2)
            for key, color, label, mark in [
                ('motif_shape_jsd', blue, 'Motif JSD', 'o'),
                ('dwell_w1_min', orange, 'Dwell W1', '^'),
                ('occupancy_w1_min', teal, 'Occupancy W1', 's')]:
                vals = [f['individual']['reference'][key]['ratio'] for f in folds]
                bottom.plot(x, vals, marker=mark, color=color, lw=1.6, markersize=5, label=label)
            bottom.set_ylim(0, 1.62)
            bottom.set_yticks([0, .5, 1, 1.5])
            bottom.set_xticks(x, ['3 weeks\n7 Nov', '4 weeks\n14 Nov', '5 weeks\n21 Nov'])
        axes[0, 0].set_ylabel('Group coverage (%)')
        axes[1, 0].set_ylabel('Individual distance / reference')
        axes[0, 0].legend(loc='lower left', bbox_to_anchor=(-.02, 1.18), frameon=False, ncol=2)
        # The second legend describes the lower panels in both columns.
        h, labels = axes[1, 0].get_legend_handles_labels()
        axes[0, 1].legend(h, labels, loc='lower left', bbox_to_anchor=(-.03, 1.18), frameon=False,
                          ncol=3, columnspacing=1.25, handlelength=1.6)
        fig.text(.52, .035, 'Training history and first day of the evaluation week in 2016', ha='center')
        fig.savefig(results/'stability.svg', metadata={'Date': None})
        fig.savefig(Path(cache)/'preview.png', dpi=105)
        from shutil import copyfile
        # Keep a local preview beside the ignored extraction for checking the published SVG.
        from .e2_run import ROOT
        ROOT.mkdir(exist_ok=True, parents=True)
        copyfile(Path(cache)/'preview.png', ROOT/'stability.png')
        plt.close(fig)


if __name__ == '__main__':
    main()
