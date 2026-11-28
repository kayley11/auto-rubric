from pathlib import Path
import label_studio

# Execute the installed, pinned Community settings in this settings namespace.
# Its Sentry initialiser consults django.conf.settings during import; importing
# it with `from ... import *` would leave that namespace partially initialised.
_native = Path(label_studio.__file__).parent / 'core/settings/label_studio.py'
exec(compile(_native.read_text(), str(_native), 'exec'), globals())

AUTORUBRIC_REVIEW_ROOT = Path(__file__).resolve().parent
TEMPLATES[0]['DIRS'].append(str(AUTORUBRIC_REVIEW_ROOT / 'templates'))
ROOT_URLCONF = 'review_urls'
INSTALLED_APPS += ['review_bridge.apps.ReviewBridgeConfig']  # noqa: F405
MIDDLEWARE += ['review_bridge.middleware.FrozenReviewMiddleware']  # noqa: F405
MIDDLEWARE = [m for m in MIDDLEWARE if m != 'core.middleware.DisableCSRF']
ALLOWED_HOSTS = ['127.0.0.1', 'localhost', 'testserver']
_review_port = __import__('os').environ.get('AUTORUBRIC_REVIEW_PORT', '8088')
CSRF_TRUSTED_ORIGINS = [f'http://127.0.0.1:{_review_port}', f'http://localhost:{_review_port}']
SESSION_COOKIE_NAME = 'autorubric_labelstudio_session_v1'
CSRF_COOKIE_NAME = 'csrftoken'
COLLECT_ANALYTICS = False
SENTRY_DSN = ''
FRONTEND_SENTRY_DSN = ''
FEATURE_FLAGS_OFFLINE = True
DISABLE_SIGNUP_WITHOUT_LINK = True
LOCAL_FILES_SERVING_ENABLED = False
if __import__('os').environ.get('AUTORUBRIC_REVIEW_QA') == '1':
    SESSION_COOKIE_NAME = 'autorubric_labelstudio_qa_session'
    CSRF_COOKIE_NAME = 'autorubric_labelstudio_qa_csrf'
