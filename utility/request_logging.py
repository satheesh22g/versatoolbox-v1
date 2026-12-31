"""Report request failures in production without emitting request data."""
import logging

from django.db import DatabaseError, InterfaceError
from psycopg import Error as PsycopgError


_DATABASE_ERRORS = (DatabaseError, InterfaceError, PsycopgError)
_DATABASE_FAILURE_MARKERS = (
    ('channel_binding', ('channel binding',)),
    ('certificate_verification', (
        'certificate verify failed', 'certificate verification failed',
        'does not match host name', 'does not match the host name',
        'unable to get local issuer certificate',
    )),
    ('certificate_configuration', ('root certificate file', 'system root certificates')),
    ('authentication', (
        'authentication failed', 'no password supplied', 'no pg_hba.conf entry',
    )),
    ('dns', (
        'could not translate host name', 'could not resolve host',
        'name or service not known', 'temporary failure in name resolution',
        'getaddrinfo failed',
    )),
    ('connection_timeout', ('connection timed out', 'connection timeout', 'timeout expired')),
    ('connection_unavailable', ('connection refused', 'network is unreachable', 'no route to host')),
)


def _database_failure(error):
    if not isinstance(error, _DATABASE_ERRORS):
        return None

    # Django chains the original psycopg error. Read it only to select a fixed label.
    driver_error = error.__cause__ if isinstance(error.__cause__, PsycopgError) else error
    sqlstate = getattr(driver_error, 'sqlstate', None) or ''
    if sqlstate.startswith('28'):
        return 'authentication'
    message = str(driver_error).casefold()
    for category, markers in _DATABASE_FAILURE_MARKERS:
        if any(marker in message for marker in markers):
            return category
    return 'other'


class PrivateRequestFormatter(logging.Formatter):
    def format(self, record):
        request = getattr(record, 'request', None)
        match = getattr(request, 'resolver_match', None)
        route = getattr(match, 'view_name', None) or 'unresolved'
        status = getattr(record, 'status_code', None)
        exception = record.exc_info[0] if record.exc_info else None
        error_type = exception.__name__ if exception else 'none'
        failure = _database_failure(record.exc_info[1]) if record.exc_info else None
        database_detail = f' db_failure={failure}' if failure else ''
        return (
            f'{record.levelname} {record.name} status={status} '
            f'route={route} exception={error_type}{database_detail}'
        )
