"""Initial single-worker configuration for the Render Free service."""
import os

bind = '0.0.0.0:' + os.environ.get('PORT', '8000')
workers = 1
worker_class = 'sync'
timeout = 60
graceful_timeout = 30
limit_request_line = 4094
accesslog = '-'
errorlog = '-'
access_log_format = '%(s)s %(L)s'
# Django handles the trusted proxy protocol header in production settings.
forwarded_allow_ips = ''
