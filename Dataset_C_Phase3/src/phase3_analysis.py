"""Reproduce the Phase 2 cohort and perform the Phase 3 inference in task order."""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from definitions import B, L, R, GROUPS, FA_GROUPS, clean_mri, clean_uds
from phase3_io import resolve, sha

ROOT = Path(__file__).resolve().parents[1]
X = 'MOCA_CLEAN'
OUTCOMES = [X, B]
ALPHA = .05
SEED = 403100076
REPS = 20000
LABELS = {X: 'نمرهٔ MoCA', B: 'ضخامت انتورینال'}
UNITS = {X: 'امتیاز', B: 'میلی‌متر'}


def load_cohort(data_dir):
    """Retain the only available record per ID in each modality."""
    files = {stem: resolve(data_dir, stem, ext) for stem, ext in [
        ('udslong_imputed', '.csv'), ('mriscanclean', '.csv'),
        ('combined_adjacency_matrix', '.csv'), ('amarpr', '.pdf')]}
    inventory = pd.DataFrame([
        dict(input=stem, filename=path.name, bytes=path.stat().st_size, sha256=sha(path))
        for stem, path in files.items()])
    u = pd.read_csv(files['udslong_imputed'], dtype={'NACCID': 'string'})
    m = pd.read_csv(files['mriscanclean'], dtype={'NACCID': 'string'})
    for frame, fields in [(u, ['NACCUDSD', 'MOCATOTS', 'NACCAGE', 'SEX', 'EDUC']),
                          (m, ['NACCUDSD', L, R])]:
        absent = (set(fields) | {'NACCID'}) - set(frame)
        if absent:
            raise ValueError(f'Missing columns: {sorted(absent)}')
        if not (frame.NACCID.is_unique and frame.NACCID.notna().all()
                and frame.NACCID.str.fullmatch(r'NACC\d+').all()):
            raise ValueError('NACCID missing, malformed or repeated. Review the visit-selection rule.')
    uc = clean_uds(u)
    mc = clean_mri(m[['NACCID', 'NACCUDSD', L, R]])
    joined = uc.merge(mc, on='NACCID', how='outer', suffixes=('_uds', '_mri'),
                      validate='one_to_one', indicator=True)
    linked = joined.loc[joined._merge.eq('both')].copy()
    linked['GROUP'] = linked.NACCUDSD_uds
    status = linked.GROUP.isin(GROUPS)
    moca = linked.MOCA_VALID
    both_hemi = linked[B].notna()
    principal = linked.loc[status & moca & both_hemi, ['NACCID', 'GROUP', X, B]].copy()
    if principal.empty or principal.groupby('GROUP').size().reindex(GROUPS).fillna(0).min() < 3:
        raise ValueError('Insufficient eligible data for four-group inference.')
    flow = pd.DataFrame([
        ('uds_rows', len(u)), ('uds_unique', u.NACCID.nunique()),
        ('uds_duplicate_ids', u.NACCID.duplicated().sum()),
        ('mri_rows', len(m)), ('mri_unique', m.NACCID.nunique()),
        ('mri_duplicate_ids', m.NACCID.duplicated().sum()), ('linked', len(linked)),
        ('uds_only', joined._merge.eq('left_only').sum()),
        ('mri_only', joined._merge.eq('right_only').sum()),
        ('discordant_status', linked.NACCUDSD_uds.ne(linked.NACCUDSD_mri).sum()),
        ('excluded_status', (~status).sum()), ('excluded_moca', (status & ~moca).sum()),
        ('excluded_mri', (status & moca & ~both_hemi).sum()), ('principal', len(principal))
    ], columns=['stage', 'n'])
    availability = pd.DataFrame([
        dict(group=g, label=FA_GROUPS[g], linked_n=int(linked.GROUP.eq(g).sum()),
             principal_n=int(principal.GROUP.eq(g).sum())) for g in GROUPS])
    availability['retained'] = availability.principal_n / availability.linked_n
    missing_rows = [
        ('UDS raw', 'NACCUDSD', u.NACCUDSD.isna(), uc.STATUS_VALID),
        ('UDS raw', 'MOCATOTS', u.MOCATOTS.isna(), uc.MOCA_VALID),
        ('MRI raw', L, m[L].isna(), mc[L+'_CLEAN'].notna()),
        ('MRI raw', R, m[R].isna(), mc[R+'_CLEAN'].notna()),
        ('MRI raw', B, m[[L,R]].isna().any(axis=1), mc[B].notna()),
        ('linked', X, linked.MOCATOTS.isna(), moca),
        ('linked', B, linked[[L,R]].isna().any(axis=1), both_hemi),
        *[('principal', v, principal[v].isna(), principal[v].notna()) for v in OUTCOMES],
    ]
    missingness = pd.DataFrame([
        dict(stage=stage, variable=v, n=len(valid), explicit_na=int(raw.sum()),
             unavailable=int((~valid).sum()), unavailable_share=float((~valid).mean()))
        for stage, v, raw, valid in missing_rows])
    moca_audit = pd.DataFrame([
        ('special', int(uc.MOCA_SPECIAL.sum())),
        ('fractional_in_range', int(uc.MOCA_FRACTIONAL.sum())),
        ('other_out_of_range_nonmissing', int((uc.MOCATOTS.notna() & ~uc.MOCA_SPECIAL & ~uc.MOCA_INRANGE).sum())),
        ('empty_or_nonnumeric', int(uc.MOCATOTS.isna().sum())),
    ], columns=['reason', 'n'])
    a = pd.read_csv(files['combined_adjacency_matrix'], index_col=0)
    adjacency = dict(rows=len(a), columns=a.shape[1], has_participant_key='NACCID' in a.columns,
                     used_in_inference=False)
    return principal, inventory, flow, availability, missingness, moca_audit, adjacency


# Tasks 1 and 3. Sample mean, ddof=1 SE and two-sided Student t intervals.
def estimate_means(cohort):
    rows = []
    for outcome in OUTCOMES:
        x = cohort[outcome].to_numpy()
        n = len(x)
        mean, sd = x.mean(), x.std(ddof=1)
        se = sd / np.sqrt(n)
        half = stats.t.ppf(1-ALPHA/2, n-1) * se
        rows.append(dict(outcome=outcome, unit=UNITS[outcome], n=n, estimate=mean, sd=sd,
                         se=se, df=n-1, low=mean-half, high=mean+half))
    return pd.DataFrame(rows)


# Task 2. A finite empirical reference distribution sampled with replacement.
def simulate_means(cohort, rng):
    n_values, draws, rows = (25, 100, 400), {}, []
    x = cohort[X].to_numpy()
    for n in n_values:
        simulated = np.concatenate([
            x[rng.integers(0, len(x), size=(1000, n))].mean(axis=1)
            for _ in range(REPS // 1000)])
        draws[n] = simulated
        rows.append(dict(n=n, repetitions=REPS, reference_mean=x.mean(),
                         simulation_mean=simulated.mean(), simulation_se=simulated.std(ddof=1),
                         theoretical_se=x.std(ddof=0)/np.sqrt(n),
                         skew=stats.skew(simulated, bias=False),
                         q025=np.quantile(simulated, .025), q975=np.quantile(simulated, .975)))
    return pd.DataFrame(rows), draws


# Tasks 4–6. Contrast chosen from the endpoints of the established cognitive grouping.
def welch_contrast(cohort, outcome):
    d, normal = [cohort.loc[cohort.GROUP.eq(g), outcome].to_numpy() for g in (4, 1)]
    nd, nn = len(d), len(normal)
    vd, vn = d.var(ddof=1), normal.var(ddof=1)
    parts = np.array([vd/nd, vn/nn])
    se = np.sqrt(parts.sum())
    df = parts.sum()**2 / np.sum(parts**2 / [nd-1, nn-1])
    delta = d.mean()-normal.mean()
    t = delta / se
    half = stats.t.ppf(1-ALPHA/2, df)*se
    pooled_sd = np.sqrt(((nd-1)*vd+(nn-1)*vn)/(nd+nn-2))
    df_standard = nd + nn - 2
    correction = 1 - 3/(4*df_standard-1)
    return dict(outcome=outcome, unit=UNITS[outcome], n_dementia=nd, n_normal=nn,
                mean_dementia=d.mean(), mean_normal=normal.mean(),
                sd_dementia=np.sqrt(vd), sd_normal=np.sqrt(vn), estimate=delta, se=se,
                df=df, low=delta-half, high=delta+half, statistic=t,
                p_raw=2*stats.t.sf(abs(t), df), hedges_g=correction*delta/pooled_sd)


def holm(p):
    p = np.asarray(p)
    order = np.argsort(p)
    adjusted = np.empty_like(p)
    adjusted[order] = np.minimum(1, np.maximum.accumulate(p[order]*np.arange(len(p), 0, -1)))
    return adjusted


# Task 7 and C5. Reuse an index for each pair of measurements in the same row.
def bootstrap_rows(rng, cohort, contrasts):
    x = cohort[OUTCOMES].to_numpy()
    groups = {g: cohort.loc[cohort.GROUP.eq(g), OUTCOMES].to_numpy() for g in GROUPS}
    medians, differences, eta = [], [], []
    for _ in range(REPS // 500):
        sample = x[rng.integers(0, len(x), size=(500, len(x)))]
        medians.append(np.median(sample[:, :, 1], axis=1))
        by_group = {g: values[rng.integers(0, len(values), size=(500, len(values)))]
                    for g, values in groups.items()}
        group_means = {g: a.mean(axis=1) for g, a in by_group.items()}
        differences.append(group_means[4] - group_means[1])
        grand_mean = sum(group_means[g][:, 1]*len(groups[g]) for g in GROUPS)/len(x)
        between = sum(len(groups[g])*(group_means[g][:, 1]-grand_mean)**2 for g in GROUPS)
        within = sum(((a[:,:,1]-group_means[g][:, None, 1])**2).sum(axis=1)
                     for g, a in by_group.items())
        eta.append(between/(between+within))
    median_draws = np.concatenate(medians)
    delta_draws = np.concatenate(differences)
    eta_draws = np.concatenate(eta)
    sl, sh, rank, coverage = sign_interval(x[:, 1])
    specs = [('MRI_median', np.median(x[:, 1]), median_draws, sl, sh, 'sign_order_stat')]
    specs.extend((row.outcome, row.estimate, delta_draws[:, i], row.low, row.high, 'Welch_t')
                 for i, row in enumerate(contrasts.itertuples()))
    rows = []
    for label, estimate, draws, std_lo, std_hi, standard in specs:
        low, high = np.quantile(draws, [ALPHA/2, 1-ALPHA/2])
        rows.append(dict(quantity=label, estimate=estimate, bootstrap_se=draws.std(ddof=1),
                         bootstrap_low=low, bootstrap_high=high, standard=standard,
                         standard_low=std_lo, standard_high=std_hi,
                         skew=stats.skew(draws, bias=False), repetitions=REPS))
    return pd.DataFrame(rows), (median_draws, delta_draws), eta_draws, rank, coverage


def sign_interval(x):
    """Central order-statistic interval for a median, ≥ nominal under iid continuous sampling."""
    x = np.sort(x)
    n = len(x)
    k = int(stats.binom.ppf(ALPHA/2, n, .5))
    return x[k-1], x[n-k], k, 1-2*stats.binom.cdf(k-1, n, .5)


# Task 8 and C4. Welch one-way ANOVA is the primary omnibus MRI test.
def one_way(cohort):
    groups = {g: cohort.loc[cohort.GROUP.eq(g), B].to_numpy() for g in GROUPS}
    a = list(groups.values())
    n = len(cohort)
    k = len(a)
    grand = cohort[B].mean()
    ssb = sum(len(y)*(y.mean()-grand)**2 for y in a)
    ssw = sum(((y-y.mean())**2).sum() for y in a)
    msw = ssw/(n-k)
    records = []
    for method, result, denominator in [
        ('Welch', stats.f_oneway(*a, equal_var=False), welch_df(a)),
        ('Classical', stats.f_oneway(*a), n-k),
        ('Welch_without_group_2', stats.f_oneway(groups[1], groups[3], groups[4], equal_var=False),
         welch_df([groups[1], groups[3], groups[4]])),
        ('Brown_Forsythe', stats.levene(*a, center='median'), n-k)]:
        is_sensitivity = method == 'Welch_without_group_2'
        records.append(dict(method=method, n=n-len(groups[2]) if is_sensitivity else n,
                            df1=k-2 if is_sensitivity else k-1, df2=denominator,
                            statistic=result.statistic, p_raw=result.pvalue))
    details = []
    for g, y in groups.items():
        details.append(dict(group=g, label=FA_GROUPS[g], n=len(y), mean=y.mean(),
                            sd=y.std(ddof=1), skew=stats.skew(y,bias=False),
                            median=np.median(y), minimum=y.min(), maximum=y.max(),
                            shapiro_w=stats.shapiro(y).statistic, shapiro_p=stats.shapiro(y).pvalue))
    effect = dict(eta_squared=ssb/(ssb+ssw),
                  omega_squared=(ssb-(k-1)*msw)/(ssb+ssw+msw),
                  ss_between=ssb, ss_within=ssw, ms_within=msw)
    return pd.DataFrame(records), pd.DataFrame(details), effect, groups


def welch_df(groups):
    n = np.array([len(y) for y in groups])
    w = n/np.array([y.var(ddof=1) for y in groups])
    term = np.sum((1-w/w.sum())**2/(n-1))
    return (len(groups)**2-1)/(3*term)


def analyze(data_dir, root):
    root = Path(root)
    (root/'tables').mkdir(parents=True, exist_ok=True)
    cohort, inv, flow, availability, missingness, audit, adjacency = load_cohort(data_dir)
    with (ROOT/'docs/phase2_reference.json').open(encoding='utf-8') as f:
        ref = json.load(f)
    actual_hash = dict(zip(inv.input, inv.sha256))
    continuity = dict(
        hashes_equal=actual_hash == ref['input_sha256'], n_equal=len(cohort) == ref['n'],
        means_equal=all(np.isclose(cohort[c].mean(), ref['means'][c], atol=5e-10, rtol=0)
                        for c in OUTCOMES))
    if not all(continuity.values()):
        print('Input fingerprint or cohort differs from Phase 2. Inspect continuity audit.')
    rng_sampling, rng_boot = [np.random.default_rng(s) for s in np.random.SeedSequence(SEED).spawn(2)]
    estimates = estimate_means(cohort)
    sampling, draws = simulate_means(cohort, rng_sampling)
    contrasts = pd.DataFrame([welch_contrast(cohort, c) for c in OUTCOMES])
    boot, boot_draws, eta_draws, sign_rank, sign_coverage = bootstrap_rows(rng_boot, cohort, contrasts)
    anova, groups, anova_effect, group_mri = one_way(cohort)
    tests = pd.DataFrame([
        dict(test=f'Welch_t_{r.outcome}', statistic=r.statistic, df1=r.df, df2=np.nan, p_raw=r.p_raw)
        for r in contrasts.itertuples()] + [
        dict(test='Welch_F_MRI', statistic=anova.iloc[0].statistic,
             df1=anova.iloc[0].df1, df2=anova.iloc[0].df2, p_raw=anova.iloc[0].p_raw)])
    tests['p_holm'] = holm(tests.p_raw)
    tests['reject_holm_0.05'] = tests.p_holm.lt(ALPHA)
    effects = contrasts[['outcome','unit','estimate','low','high','hedges_g']].copy()
    low, high = np.quantile(eta_draws, [ALPHA/2, 1-ALPHA/2])
    effects = pd.concat([effects, pd.DataFrame([dict(outcome='MRI_eta_squared', unit='fraction',
        estimate=anova_effect['eta_squared'], low=low, high=high)])], ignore_index=True)
    tables = {'00_inputs': inv, '01_estimates': estimates, '02_sampling': sampling,
              '04_contrasts': contrasts, '05_tests': tests, '07_bootstrap': boot, '08_anova': anova,
              '08_groups': groups, '09_effects': effects, 'c1_flow': flow,
              'c1_availability': availability, 'c1_missingness': missingness, 'c1_moca_audit': audit}
    for name, table in tables.items():
        table.to_csv(root/f'tables/p3_{name}.csv', index=False, encoding='utf-8-sig', float_format='%.14g')
    meta = dict(n=len(cohort), alpha=ALPHA, seed=SEED, repetitions=REPS, continuity=continuity,
                adjacency=adjacency, sign_rank=sign_rank, sign_coverage=sign_coverage,
                anova_effect=anova_effect, moca_skew=float(stats.skew(cohort[X], bias=False)),
                mri_skew=float(stats.skew(cohort[B], bias=False)))
    (root/'tables/p3_results.json').write_text(json.dumps(meta, indent=2), encoding='utf-8')
    return tables, meta, draws, boot_draws, group_mri


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path, default=ROOT/'data/raw')
    parser.add_argument('--out-dir', type=Path, default=ROOT)
    parser.add_argument('--skip-pdf', action='store_true')
    parser.add_argument('--execute-notebook', action='store_true')
    args = parser.parse_args()
    root = args.out_dir.resolve()
    data_dir = args.data_dir.resolve()
    tables, meta, draws, boot_draws, group_mri = analyze(data_dir, root)
    from phase3_plots import make_plots
    from phase3_report import make_report
    make_plots(root, tables, draws, boot_draws, group_mri)
    make_report(root, tables, meta, pdf=not args.skip_pdf)
    print(f"Analyzed {meta['n']} linked participants. Tables and report: {root}")
    if args.execute_notebook:
        from phase3_notebook import make_notebook
        make_notebook(root, data_dir)


if __name__ == '__main__':
    main()
