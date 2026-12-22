"""Cross-check participant selection and inference independently of the analysis pipeline."""
import argparse
import csv
import json
import math
from pathlib import Path
import tempfile

import numpy as np
import pandas as pd
from scipy import stats

from definitions import B, L, R
from phase3_io import resolve
from phase3_analysis import ROOT, X, analyze


def independently_read_cohort(data_dir):
    with resolve(data_dir, 'mriscanclean', '.csv').open(encoding='utf-8-sig', newline='') as f:
        mri = {r['NACCID']: (float(r[L]), float(r[R])) for r in csv.DictReader(f)}
    pairs = []
    with resolve(data_dir, 'udslong_imputed', '.csv').open(encoding='utf-8-sig', newline='') as f:
        for r in csv.DictReader(f):
            g, score = float(r['NACCUDSD']), float(r['MOCATOTS'])
            hemispheres = mri.get(r['NACCID'], ())
            if (g in (1,2,3,4) and math.isfinite(score) and 0 <= score <= 30
                    and score.is_integer() and len(hemispheres) == 2
                    and all(math.isfinite(x) and x > 0 for x in hemispheres)):
                pairs.append((int(g), score, math.fsum(hemispheres)/2))
    return np.array(pairs)


def validate(data_dir, root):
    d = independently_read_cohort(data_dir)
    def table(name):
        return pd.read_csv(root/f'tables/p3_{name}.csv')
    meta = json.loads((root/'tables/p3_results.json').read_text())
    assert len(d) == meta['n'] == 984
    np.testing.assert_array_equal(np.bincount(d[:,0].astype(int))[1:], [636,4,226,118])
    assert all(meta['continuity'].values())
    estimates = table('01_estimates')
    contrasts = table('04_contrasts')
    for i, column in enumerate([X,B], start=1):
        outcomes = d[:,i]
        ci = stats.ttest_1samp(outcomes, 0).confidence_interval(.95)
        row = estimates.loc[estimates.outcome.eq(column)].iloc[0]
        np.testing.assert_allclose([row.estimate,row.low,row.high],
                                   [outcomes.mean(),ci.low,ci.high], rtol=2e-12)
        dem, normal = outcomes[d[:,0]==4], outcomes[d[:,0]==1]
        contrast = stats.ttest_ind(dem, normal, equal_var=False)
        ci = contrast.confidence_interval(.95)
        row = contrasts.loc[contrasts.outcome.eq(column)].iloc[0]
        np.testing.assert_allclose([row.statistic,row.df,row.p_raw,row.low,row.high],
                                   [contrast.statistic,contrast.df,contrast.pvalue,ci.low,ci.high],
                                   rtol=2e-12)
    a = [d[d[:,0]==g,2] for g in [1,2,3,4]]
    n = np.array([len(y) for y in a])
    mu = np.array([y.mean() for y in a])
    w = n/np.array([y.var(ddof=1) for y in a])
    z = ((1-w/w.sum())**2/(n-1)).sum()
    f = (w*(mu-np.average(mu, weights=w))**2).sum()/3/(1+4*z/15)
    df = 5/z
    anova = table('08_anova').iloc[0]
    np.testing.assert_allclose([anova.statistic,anova.df2,anova.p_raw],
                               [f,df,stats.f.sf(f,3,df)], rtol=2e-12)
    tests = table('05_tests').sort_values('p_raw')
    np.testing.assert_allclose(tests.p_holm, np.maximum.accumulate(tests.p_raw.to_numpy()*[3,2,1]),
                               rtol=2e-12)
    sampling = table('02_sampling')
    assert all(np.abs(sampling.simulation_se/sampling.theoretical_se-1) < .02)
    boot = table('07_bootstrap')
    med = boot.iloc[0]
    assert med.standard_low <= med.estimate <= med.standard_high
    k = meta['sign_rank']
    np.testing.assert_allclose([med.standard_low, med.standard_high],
                               [np.sort(d[:,2])[k-1],np.sort(d[:,2])[-k]], rtol=1e-12)
    assert all(boot.bootstrap_low < boot.estimate) and all(boot.bootstrap_high > boot.estimate)
    with tempfile.TemporaryDirectory(prefix='phase3_validate_') as output:
        tables, metadata, *_ = analyze(data_dir, output)
        for name in tables:
            filename = f'p3_{name}.csv'
            assert (root/'tables'/filename).read_bytes() == (Path(output)/'tables'/filename).read_bytes(), filename
        from phase3_report import markdown_source
        assert (root/'reports/phase3.md').read_text() == markdown_source(tables, metadata)
    for name in ['01_sampling','02_bootstrap','03_groups','04_qq']:
        for ext in ['png','svg']:
            assert (root/f'figures/p3_{name}.{ext}').stat().st_size > 1000
    assert (root/'reports/phase3.pdf').read_bytes().startswith(b'%PDF')
    if (root/'notebooks/phase3.ipynb').exists():
        cells = json.loads((root/'notebooks/phase3.ipynb').read_text())['cells']
        assert all(cell['execution_count'] and not any(o['output_type']=='error' for o in cell['outputs'])
                   for cell in cells if cell['cell_type']=='code')
    print('PASS: independent cohort, both t intervals and Welch tests, Welch ANOVA, Holm, '
          'sampling SE, median ranks, deterministic tables, report source, and required figures.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path, default=ROOT/'data/raw')
    parser.add_argument('--out-dir', type=Path, default=ROOT)
    args = parser.parse_args()
    validate(args.data_dir, args.out_dir)
