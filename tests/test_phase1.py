from unittest.mock import patch

import pytest
from django.core.exceptions import ImproperlyConfigured

from utility.base_settings import _database


def test_pooler_settings_require_verification_and_do_not_connect():
    with patch.dict('os.environ', {'VERSATOOLBOX_DATABASE_POOLED_URL':
        'postgresql://user:example@db.example.invalid/django?sslmode=require&channel_binding=require'}):
        config = _database("VERSATOOLBOX_DATABASE_POOLED_URL")
    assert config['HOST'] == 'db.example.invalid'
    assert config['OPTIONS']['sslmode'] == 'verify-full'
    assert config['OPTIONS']['sslrootcert']
    assert config['OPTIONS']['channel_binding'] == 'require'
    assert config['DISABLE_SERVER_SIDE_CURSORS']
    assert config['CONN_MAX_AGE'] == 0


def test_database_url_rejects_unverified_connections():
    with patch.dict('os.environ', {'VERSATOOLBOX_DATABASE_POOLED_URL':
                                   'postgresql://localhost/django?sslmode=disable'}):
        with pytest.raises(ImproperlyConfigured):
            _database("VERSATOOLBOX_DATABASE_POOLED_URL")
