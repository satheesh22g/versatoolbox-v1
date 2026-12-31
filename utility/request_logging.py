"""Report request failures in production without emitting request data."""
import logging


class PrivateRequestFormatter(logging.Formatter):
    def format(self, record):
        request = getattr(record, 'request', None)
        match = getattr(request, 'resolver_match', None)
        route = getattr(match, 'view_name', None) or 'unresolved'
        status = getattr(record, 'status_code', None)
        exception = record.exc_info[0] if record.exc_info else None
        error_type = exception.__name__ if exception else 'none'
        return (
            f'{record.levelname} {record.name} status={status} '
            f'route={route} exception={error_type}'
        )
