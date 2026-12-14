from pathlib import Path
import yaml

# A wheel carries the catalog next to this module. Source installs use the repository copy.
_package = Path(__file__).resolve().parent
_metrics = _package / 'metrics.yaml'
if _package.parent.name == 'src' and not _metrics.is_file():
    _metrics = _package.parents[1] / 'catalog' / 'metrics.yaml'

CATALOG = yaml.safe_load(_metrics.read_text(encoding='utf-8'))
DEFINITIONS = {key:value['definition'] for key,value in CATALOG['metrics'].items()}
