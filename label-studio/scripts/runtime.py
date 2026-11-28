"""Isolated local Label Studio environment; no existing AutoRubric settings are changed."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def setup():
    import label_studio
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(Path(label_studio.__file__).parent))
    defaults = {
        'DJANGO_SETTINGS_MODULE': 'review_settings',
        'LABEL_STUDIO_BASE_DATA_DIR': str(ROOT / '.runtime/label_studio'),
        'LABEL_STUDIO_DATABASE': str(ROOT / '.runtime/label_studio/label_studio.sqlite3'),
        'LABEL_STUDIO_COLLECT_ANALYTICS': 'false',
        'COLLECT_ANALYTICS': 'false',
        'LABEL_STUDIO_SENTRY_DSN': '', 'SENTRY_DSN': '',
        'LABEL_STUDIO_FRONTEND_SENTRY_DSN': '', 'FRONTEND_SENTRY_DSN': '',
        'LABEL_STUDIO_DISABLE_SIGNUP_WITHOUT_LINK': 'true',
        'LABEL_STUDIO_LOCAL_FILES_SERVING_ENABLED': 'false',
        'LABEL_STUDIO_HOST': 'http://127.0.0.1:'+os.environ.get('AUTORUBRIC_REVIEW_PORT','8088'),
        'LABEL_STUDIO_LOG_LEVEL': 'WARNING',
        'LOG_LEVEL': 'WARNING',
        'LABEL_STUDIO_FEATURE_FLAGS_OFFLINE': 'true',
        'LABEL_STUDIO_LATEST_VERSION_CHECK': 'false',
    }
    for key, value in defaults.items():
        os.environ.setdefault(key, value)
    (ROOT / '.runtime/label_studio').mkdir(parents=True, exist_ok=True)
    import django
    django.setup()
