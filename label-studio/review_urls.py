from django.urls import path
from label_studio.core.urls import urlpatterns as native_patterns
from review_bridge import views
from review_bridge import clinician

urlpatterns = [
    path('autorubric/review/<int:task_id>/', clinician.page, name='autorubric-clinician-review'),
    path('autorubric/api/review/<int:task_id>/<str:operation>/', clinician.api, name='autorubric-clinician-review-api'),
    path('autorubric/assets/<str:name>', clinician.asset, name='autorubric-review-asset'),
    path('autorubric/local-open/<str:token>', views.local_open, name='autorubric-local-open'),
    path('autorubric/', views.home, name='autorubric-home'),
    path('autorubric/cases/', views.case_library, name='autorubric-case-library'),
    path('autorubric/health', views.local_health, name='autorubric-local-health'),
    path('autorubric/csrf.js', views.csrf_script, name='autorubric-csrf-script'),
    path('autorubric/export.json', views.export_json, name='autorubric-export-json'),
    path('autorubric/export.csv', views.export_csv, name='autorubric-export-csv'),
    path('autorubric/rubric.pdf', views.rubric_pdf, name='autorubric-rubric'),
] + native_patterns
