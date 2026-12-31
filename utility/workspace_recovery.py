"""Turn known schema upgrade failures into a recovery page without exposing SQL."""
import logging

from django.db import OperationalError
from django.shortcuts import render

logger = logging.getLogger(__name__)
WORKSPACE_PREFIXES = ('/expenses/', '/add_expense/', '/delete_expense/', '/calories/',
                      '/delete/', '/recipes/', '/display-messages/', '/mark-as-read/',
                      '/quizzes/', '/quiz/', '/leaderboard/', '/user_scores/')
TABLE_PREFIXES = ('expense_tracker_', 'calories_tracker_', 'mealrecipes_', 'api_contactmessage', 'quiz_')


class WorkspaceSchemaRecovery:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_exception(self, request, exception):
        if not isinstance(exception, OperationalError) or not request.path.startswith(WORKSPACE_PREFIXES):
            return None
        message = str(exception).lower()
        if not message.startswith(('no such column:', 'no such table:')):
            return None
        if not any(prefix in message for prefix in TABLE_PREFIXES):
            return None
        logger.warning('Workspace requires database migrations: %s', request.resolver_match.url_name)
        return render(request, 'schema-recovery.html', status=503)
