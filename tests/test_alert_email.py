import os
from pathlib import Path
import smtplib
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import security_history
import send_alert_email as email_alerts


class AlertEmailTests(unittest.TestCase):
    def setUp(self):
        self.journal = sqlite3.connect(':memory:')
        self.journal.row_factory = sqlite3.Row
        security_history.initialize(self.journal)
        self.checkpoint = sqlite3.connect(':memory:')
        self.addCleanup(self.journal.close)
        self.addCleanup(self.checkpoint.close)

    def record(self, fingerprint, owner='a', kind='policy_drift'):
        security_history.record(self.journal, fingerprint, owner*32, kind, 'PRIVATE',
                                1796800000)
        self.journal.commit()

    def test_new_destination_skips_history_then_delivers_once(self):
        self.record('historic')
        sent = []
        self.assertEqual(email_alerts.deliver(self.journal, self.checkpoint, 'route', sent.append), 0)
        self.record('new', owner='b')
        self.assertEqual(email_alerts.deliver(self.journal, self.checkpoint, 'route', sent.append), 1)
        self.assertEqual(email_alerts.deliver(self.journal, self.checkpoint, 'route', sent.append), 0)

        message = email_alerts.alert_message('sender@example.com', 'recipient@example.net', sent[0])
        self.assertIn('Policy configuration drift', str(message['Subject']))
        self.assertIn('Severity: high', message.get_content())
        self.assertNotIn('PRIVATE', message.get_content())
        self.assertNotIn('b'*32, message.get_content())

    def test_relay_failure_retries_only_events_not_already_accepted(self):
        delivered = []
        email_alerts.deliver(self.journal, self.checkpoint, 'route', delivered.append)
        self.record('first')
        self.record('second', owner='b')

        def relay(event):
            if delivered:
                raise smtplib.SMTPServerDisconnected
            delivered.append(event['id'])

        with self.assertRaises(smtplib.SMTPServerDisconnected):
            email_alerts.deliver(self.journal, self.checkpoint, 'route', relay)
        email_alerts.deliver(self.journal, self.checkpoint, 'route',
                             lambda event: delivered.append(event['id']))
        self.assertEqual(delivered, [1, 2])

    def test_synthetic_email_uses_authenticated_tls(self):
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory)/'smtp-password').write_text('fixture-password')
            env = {'SMTP_FROM':'sender@example.com', 'SMTP_TO':'recipient@example.net',
                   'SMTP_HOST':'relay.example.com', 'SMTP_USERNAME':'sender@example.com',
                   'CREDENTIALS_DIRECTORY':directory}
            with patch.dict(os.environ, env, clear=True), patch.object(sys, 'argv', ['mail', 'test']), \
                 patch.object(email_alerts.smtplib, 'SMTP_SSL') as connector, patch('builtins.print'):
                self.assertEqual(email_alerts.main(), 0)
            connector.assert_called_once()
            self.assertEqual(connector.call_args.args, ('relay.example.com', 465))
            self.assertTrue(connector.call_args.kwargs['context'].check_hostname)
            relay = connector.return_value
            relay.login.assert_called_once_with('sender@example.com', 'fixture-password')
            mail = relay.send_message.call_args.args[0]
            self.assertEqual(mail['To'], 'recipient@example.net')
            self.assertIn('synthetic', mail.get_content())
