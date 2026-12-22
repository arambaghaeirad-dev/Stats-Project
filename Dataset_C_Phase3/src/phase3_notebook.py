"""Generate and execute the Phase 3 notebook against the supplied inputs."""
from pathlib import Path
from contextlib import chdir
from unittest.mock import patch
from html import escape
import tempfile

import markdown
import nbformat as nbf
from IPython.core.interactiveshell import InteractiveShell
from IPython.utils.capture import capture_output

from phase3_analysis import ROOT


def make_notebook(root, data_dir):
    destination = root/'notebooks'
    destination.mkdir(parents=True, exist_ok=True)
    cells = [
        nbf.v4.new_markdown_cell('# فاز سوم — NACC UDS + MRI\nآرام بقائی راد · ۴۰۳۱۰۰۰۷۶'),
        nbf.v4.new_code_cell("""from pathlib import Path
from contextlib import chdir
from unittest.mock import patch
import os
import sys
from IPython.display import display, Image

project = Path.cwd()
if not (project/'src').is_dir():
    project = project.parent
sys.path.insert(0, str(project/'src'))
from phase3_analysis import analyze
from phase3_plots import make_plots
from phase3_report import make_report

data_dir = Path(os.environ.get('NACC_DATA_DIR', project/'data/raw'))
out = Path(os.environ.get('NACC_PHASE3_OUT', project))
tables, meta, draws, boot_draws, group_mri = analyze(data_dir, out)
make_plots(out, tables, draws, boot_draws, group_mri)
print('Participants:', meta['n'], '· seed:', meta['seed'])
print('Phase 2 reference checks:', meta['continuity'])
"""),
        nbf.v4.new_markdown_cell('## ۱ تا ۳. برآوردگر، نمونه‌گیری و فاصلهٔ اطمینان'),
        nbf.v4.new_code_cell("""display(tables['01_estimates'], tables['02_sampling'])
display(Image(filename=str(out/'figures/p3_01_sampling.png')))"""),
        nbf.v4.new_markdown_cell('## ۴ تا ۶. مقایسهٔ دو گروه، آزمون و مقدار p'),
        nbf.v4.new_code_cell("""display(tables['04_contrasts'], tables['05_tests'])"""),
        nbf.v4.new_markdown_cell('## ۷. بازنمونه‌گیری و فاصلهٔ اطمینان'),
        nbf.v4.new_code_cell("""display(tables['07_bootstrap'])
display(Image(filename=str(out/'figures/p3_02_bootstrap.png')))"""),
        nbf.v4.new_markdown_cell('## ۸ و ۹. تحلیل واریانس و اندازهٔ اثر'),
        nbf.v4.new_code_cell("""display(tables['08_groups'], tables['08_anova'], tables['09_effects'])
display(Image(filename=str(out/'figures/p3_03_groups.png')))
display(Image(filename=str(out/'figures/p3_04_qq.png')))"""),
        nbf.v4.new_markdown_cell('## ج۱ تا ج۵. پیوند، گمشدگی و شواهد استنباطی مسیر ج'),
        nbf.v4.new_code_cell("""display(tables['c1_flow'], tables['c1_moca_audit'], tables['c1_missingness'],
        tables['c1_availability'])
display(tables['07_bootstrap'].iloc[[2]])
make_report(out, tables, meta, pdf=False)"""),
    ]
    nb = nbf.v4.new_notebook(cells=cells, metadata={
        'kernelspec': {'name':'python3', 'display_name':'Python 3', 'language':'python'}})
    # Execute in a temporary output tree to verify a second, clean run.
    with tempfile.TemporaryDirectory(prefix='phase3_nb_') as output:
        shell = InteractiveShell.instance()
        env = {'NACC_DATA_DIR': str(data_dir), 'NACC_PHASE3_OUT': output}
        execution_count = 0
        with patch.dict('os.environ', env), chdir(ROOT):
            for index, cell in enumerate(nb.cells, start=1):
                cell.id = f'phase3-{index:02d}'
                if cell.cell_type != 'code':
                    continue
                execution_count += 1
                with capture_output() as captured:
                    shell.run_cell(cell.source).raise_error()
                cell.execution_count = execution_count
                for stream in ('stdout', 'stderr'):
                    content = getattr(captured, stream)
                    if content:
                        cell.outputs.append(nbf.v4.new_output('stream', name=stream, text=content))
                for rich in captured.outputs:
                    cell.outputs.append(nbf.v4.new_output(
                        'display_data', data=rich.data, metadata=rich.metadata))
        for directory in ['tables', 'figures']:
            for generated in (Path(output)/directory).iterdir():
                expected = root/directory/generated.name
                if generated.read_bytes() != expected.read_bytes():
                    raise RuntimeError(f'Notebook output disagrees with main run: {generated.name}')
    nbf.validate(nb)
    nbf.write(nb, destination/'phase3.ipynb')
    pieces = []
    for cell in nb.cells:
        if cell.cell_type == 'markdown':
            pieces.append(markdown.markdown(cell.source))
            continue
        pieces.append('<pre dir="ltr">'+escape(cell.source)+'</pre>')
        for item in cell.outputs:
            if item.output_type == 'stream':
                pieces.append('<pre dir="ltr">'+escape(item.text)+'</pre>')
            elif 'image/png' in item.data:
                pieces.append('<img src="data:image/png;base64,'+item.data['image/png']+'">')
            elif 'text/html' in item.data:
                pieces.append('<div class="output" dir="ltr">'+item.data['text/html']+'</div>')
    style = (ROOT/'assets/report.css').read_text() + '''
    body{padding:24px;max-width:1080px;margin:auto}pre,.output{overflow:auto;text-align:left;background:#eee;padding:10px}
    '''
    (destination/'phase3.html').write_text('<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8">'
        '<title>نوتبوک اجراشدهٔ فاز سوم</title><style>'+style+'</style><body>'+'\n'.join(pieces)+'</body></html>',
        encoding='utf-8')
