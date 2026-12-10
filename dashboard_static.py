"""Serve only the dashboard's published HTML pages."""
from pathlib import Path


class DashboardStaticRoutes:
    """Mixin for serving dashboard pages."""

    def serve_dashboard_file(self, req_path, project_dir, template_dir, head_only=False):
        path = req_path or '/'
        if path in ('/', '/index.html', '/token_dashboard.html'):
            target = Path(project_dir, 'templates', 'token_dashboard.html')
            self._send_static_file(target, 'text/html; charset=utf-8', head_only=head_only)
            return
        if path in ('/cron', '/cron.html', '/cron_dashboard.html'):
            for base in (Path(project_dir, 'templates'), Path(template_dir)):
                target = base / 'cron_dashboard.html'
                if target.is_file():
                    self._send_static_file(target, 'text/html; charset=utf-8', head_only=head_only)
                    return
        self.send_response(404)
        self.end_headers()

    def _send_static_file(self, target, content_type, head_only=False):
        try:
            body = target.read_bytes()
        except OSError:
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-cache')
        self.end_headers()
        if not head_only:
            self.wfile.write(body)
