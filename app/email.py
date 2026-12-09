from threading import Thread
from flask import current_app
from flask_mail import Message
from app import mail
import smtplib


def send_async_email(app, msg):
    with app.app_context():
        try:
            mail.send(msg)
            current_app.logger.debug("Email sent successfully")
        except smtplib.SMTPException as e:
            current_app.logger.error(f"Failed to send email:{e}")


def _clean_addresses(addresses):
    """Trim and lower-case the addresses and drop empty values and duplicates.
    Some mail relays reject or drop recipients written with upper case letters."""
    if isinstance(addresses, str):
        addresses = [addresses]
    cleaned = []
    for address in addresses or []:
        if not isinstance(address, str):
            continue
        address = address.strip().lower()
        if address and address not in cleaned:
            cleaned.append(address)
    return cleaned


def send_email(subject, recipients, text_body, html_body, async_send=True, cc=None):
    recipients = _clean_addresses(recipients)
    cc = [a for a in _clean_addresses(cc) if a not in recipients]
    if not recipients and not cc:
        current_app.logger.warning("Email not sent - no recipients")
        return False

    sender = current_app.config["MAIL_DEFAULT_SENDER"]
    if not sender:
        current_app.logger.warning("MAIL_DEFAULT_SENDER not set - using MAIL_USERNAME")
        sender = current_app.config["MAIL_USERNAME"]

    msg = Message(subject, sender=sender, recipients=recipients, cc=cc)
    msg.body = text_body
    msg.html = html_body

    try:
        if async_send:
            Thread(
                target=send_async_email, args=(current_app._get_current_object(), msg)
            ).start()
        else:
            mail.send(msg)
            current_app.logger.debug("Email sent successfully (sync)")
            return True
    except smtplib.SMTPException as e:
        current_app.logger.error(f"Failed to send email (sync): {e}")
        return False
