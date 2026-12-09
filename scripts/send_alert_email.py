#!/usr/bin/env python3
"""Deliver one bounded batch of sanitized pilot alerts through an SMTP relay."""

import argparse
from contextlib import closing
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import format_datetime, make_msgid
import hashlib
import os
from pathlib import Path
import re
import smtplib
import sqlite3
import ssl
import sys

from alert_rules import BY_KIND

DEFAULT_JOURNAL = Path.home() / '.local/state/gvisor-poc-worker/sessions.sqlite'
DEFAULT_CHECKPOINT = Path.home() / '.local/state/gvisor-poc-alert-mail/checkpoint.sqlite'
BATCH_SIZE = 10
ADDRESS = re.compile(r'[A-Za-z0-9.!#$%&\x27*+/=?^_`{|}~-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}')


def mailbox(value):
    if not ADDRESS.fullmatch(value):
        raise ValueError('invalid_mailbox')
    return value


def alert_message(sender, recipient, event):
    reference = hashlib.sha256(f"{event['alert_id']}:{event['id']}".encode()).hexdigest()[:24]
    observed = datetime.fromtimestamp(event['at'], timezone.utc)
    label = BY_KIND[event['kind']]['name']
    mail = EmailMessage()
    mail['From'] = sender
    mail['To'] = recipient
    mail['Date'] = format_datetime(observed, usegmt=True)
    mail['Message-ID'] = f"<sandbox-alert-{reference}@{sender.rsplit('@', 1)[1]}>"
    mail['Subject'] = f"Sandbox Console alert: {label}"
    mail.set_content(
        f"Rule: {label}\nSeverity: {event['severity']}\n"
        f"Action: {event['action']}\nObserved: {observed.isoformat()}\n"
        f"Reference: {reference}\n\nReview the alert in your local Sandbox Console.\n"
    )
    return mail


def deliver(journal, checkpoint, destination, send):
    # This lock covers the checkpoint and SMTP handoff only. The worker journal stays read-only.
    checkpoint.execute('CREATE TABLE IF NOT EXISTS progress (destination TEXT PRIMARY KEY, cursor INTEGER NOT NULL)')
    checkpoint.execute('BEGIN IMMEDIATE')
    sent = 0
    try:
        row = checkpoint.execute('SELECT cursor FROM progress WHERE destination=?', (destination,)).fetchone()
        if row is None:
            cursor = journal.execute('SELECT coalesce(max(id), 0) FROM alert_audit').fetchone()[0]
            checkpoint.execute('INSERT INTO progress VALUES (?, ?)', (destination, cursor))
            checkpoint.commit()
            return 0
        events = journal.execute("""
            SELECT audit.id, audit.alert_id, audit.action, audit.at, alerts.kind, alerts.severity
            FROM alert_audit AS audit
            JOIN security_alerts AS alerts ON alerts.id = audit.alert_id
            WHERE audit.id > ? AND audit.action IN ('opened', 'reopened')
            ORDER BY audit.id LIMIT ?
        """, (row[0], BATCH_SIZE)).fetchall()
        for event in events:
            if event['kind'] in BY_KIND and event['severity'] in ('review', 'high'):
                send(event)
                sent += 1
            checkpoint.execute('UPDATE progress SET cursor=? WHERE destination=?', (event['id'], destination))
    finally:
        # Persist deliveries accepted before a later event or relay failed. If the process
        # dies after SMTP acceptance, a retry can repeat a message with the same Message-ID.
        checkpoint.commit()
    return sent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--journal', type=Path, default=DEFAULT_JOURNAL)
    parser.add_argument('--checkpoint', type=Path, default=DEFAULT_CHECKPOINT)
    parser.add_argument('mode', choices=['dispatch', 'test'])
    args = parser.parse_args()
    smtp = None
    try:
        sender = mailbox(os.environ['SMTP_FROM'])
        recipient = mailbox(os.environ['SMTP_TO'])

        def send(mail):
            nonlocal smtp
            if smtp is None:
                host = os.environ['SMTP_HOST']
                port = int(os.environ.get('SMTP_PORT', '465'))
                password = (Path(os.environ['CREDENTIALS_DIRECTORY']) / 'smtp-password').read_text().strip()
                if not host or not password or not 1 <= port <= 65535:
                    raise ValueError('invalid_smtp_configuration')
                smtp = smtplib.SMTP_SSL(host, port, timeout=10, context=ssl.create_default_context())
                smtp.login(os.environ['SMTP_USERNAME'], password)
            smtp.send_message(mail)

        if args.mode == 'test':
            test = EmailMessage()
            test['From'], test['To'] = sender, recipient
            test['Subject'] = 'Sandbox Console test alert'
            test['Date'] = format_datetime(datetime.now(timezone.utc), usegmt=True)
            test['Message-ID'] = make_msgid(domain=sender.rsplit('@', 1)[1])
            test.set_content('This is a synthetic test of Sandbox Console email delivery. No incident was reported.\n')
            send(test)
            print('Test email accepted by SMTP relay.')
            return 0

        os.umask(0o077)
        args.checkpoint.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with closing(sqlite3.connect(args.journal.resolve().as_uri()+'?mode=ro', uri=True, timeout=5)) as journal, \
             closing(sqlite3.connect(args.checkpoint, timeout=5)) as checkpoint:
            journal.row_factory = sqlite3.Row
            destination = hashlib.sha256(f'{args.journal.resolve()}\n{recipient}'.encode()).hexdigest()
            sent = deliver(journal, checkpoint, destination, lambda event: send(alert_message(sender, recipient, event)))
        if sent:
            print(f'Alert emails accepted by SMTP relay: {sent}')
        return 0
    except (KeyError, OSError, ValueError, smtplib.SMTPException, sqlite3.Error) as exc:
        print(f'alert_email_failed: {type(exc).__name__}', file=sys.stderr)
        return 1
    finally:
        if smtp is not None:
            smtp.close()


if __name__ == '__main__':
    raise SystemExit(main())
