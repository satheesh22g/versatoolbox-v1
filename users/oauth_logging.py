import logging
import re


class RedactOAuthQuery(logging.Filter):
    def filter(self, record):
        message = record.getMessage()
        if "/accounts/google/login/callback/?" in message:
            record.msg = re.sub(r"(/accounts/google/login/callback/)\?[^\s\x22]+", r"\1", message)
            record.args = ()
        return True
