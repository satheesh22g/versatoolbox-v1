from django.conf import settings
from django.db import OperationalError, ProgrammingError
from django.db.models import Count, Q, Window

from utility.tool_registry import identify_workspace, navigation_groups


def common_context(request):
    workspace, child = identify_workspace(request.path)
    notifications = []
    trip_alerts = []
    notification_count = 0
    if request.user.is_authenticated:
        from subscriptions.dates import local_today
        from subscriptions.reminders import current_reminders, missing_subscription_schema

        try:
            alerts = current_reminders(request.user, local_today(request))
            notifications = list(alerts.annotate(
                unread_total=Window(Count('pk', filter=Q(read=False)))
            )[:5])
            notification_count = notifications[0].unread_total if notifications else 0
        except (OperationalError, ProgrammingError) as error:
            if not missing_subscription_schema(error):
                raise
        from trips.services import active_alerts
        from trips.views import missing_schema

        try:
            trip_alerts = getattr(request, 'trip_alerts', None)
            if trip_alerts is None:
                trip_alerts = request.trip_alerts = active_alerts(request.user)
        except (OperationalError, ProgrammingError) as error:
            if not missing_schema(error):
                raise
            trip_alerts = []
        notification_count += sum(not alert.read for alert in trip_alerts)
    return {
        'subscription_notifications': notifications,
        'trip_notifications': trip_alerts,
        'subscription_unread': notification_count,
        'browser_timezone': request.session.get('subscription_timezone', ''),
        'username': request.session.get('username'),
        'upload_limit': settings.MAX_UPLOAD_SIZE,
        'workspace_groups': navigation_groups(),
        'workspace_tool': workspace,
        'workspace_child': child,
    }
