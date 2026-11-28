from django.http import JsonResponse, HttpResponseRedirect
import os
import re


class FrozenReviewMiddleware:
    """Keep imported clinical inputs immutable and research exports staff-only."""
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path
        user = getattr(request, 'user', None)
        authenticated = bool(user and user.is_authenticated)
        if authenticated:
            from projects.models import Project
            project_path = re.match(r'^/(?:api/)?projects/(\d+)(?:/|$)', path)
            if project_path and Project.all_objects.filter(pk=project_path[1], deleted_at__isnull=False).exists():
                if path.startswith('/api/'):
                    return JsonResponse({'detail': 'This project is archived. Use All cases.'}, status=404)
                return HttpResponseRedirect('/autorubric/')
            task_path = re.match(r'^/api/tasks/(\d+)(?:/|$)', path)
            if task_path:
                from tasks.models import Task
                if Task.objects.filter(pk=task_path[1], project__deleted_at__isnull=False).exists():
                    return JsonResponse({'detail': 'This saved task belongs to an archived batch.'}, status=404)
        if authenticated and request.method in {'PUT', 'PATCH', 'DELETE'} and path.startswith('/api/tasks/') and '/annotations' not in path and '/drafts' not in path:
            return JsonResponse({'detail':'These imported case, task and answer snapshots are frozen. Import a new version to change them.'}, status=403)
        if authenticated and not user.is_staff and path.startswith('/api/'):
            if '/export' in path:
                return JsonResponse({'detail':'Use /autorubric/ to export your own independent reviews.'},status=403)
            if request.method in {'POST','PUT','PATCH','DELETE'}:
                allowed = path.startswith(('/api/annotations/','/api/drafts/')) or (path.startswith('/api/tasks/') and ('/annotations' in path or '/drafts' in path))
                # Data Manager view state and task navigation do not alter frozen clinical materials.
                allowed = allowed or path.startswith(('/api/dm/views','/api/dm/project','/api/current-user'))
                if not allowed:
                    return JsonResponse({'detail':'This local clinician account can review saved answers. Project, member and model changes require the researcher account.'},status=403)
        response=self.get_response(request)
        # Community's React requests assume its default CSRF bypass. Keep real
        # CSRF protection and supply a same-origin token through a small adapter.
        if not getattr(response,'streaming',False) and response.get('Content-Type','').startswith('text/html') and response.status_code==200:
            body=response.content
            if b'</head>' in body:
                from django.middleware.csrf import get_token
                get_token(request)
                response.content=body.replace(b'</head>',b'<script src="/autorubric/csrf.js"></script></head>',1)
                if os.environ.get('AUTORUBRIC_REVIEW_QA')=='1':
                    response.content=response.content.replace(b'<body',b'<body data-technical-validation="true"',1)
                    response.content=response.content.replace(b'</body>',b'<div style="position:fixed;bottom:0;left:0;z-index:2147483647;background:#fff1c2;padding:4px 12px;font:12px sans-serif">TECHNICAL VALIDATION COPY - synthetic entries, excluded from clinician data</div></body>',1)
                if response.has_header('Content-Length'):
                    response['Content-Length']=str(len(response.content))
        return response
