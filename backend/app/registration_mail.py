"""SMTP submission protocol with injected clients. No live connector in the review."""

import ssl


class Submission:
    def __init__(self, host, port, username, password, *, plain_factory, tls_factory):
        if port not in (465, 587) or not host or not username or not password:
            raise ValueError("Authenticated TLS submission is required")
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.plain = plain_factory
        self.secure = tls_factory

    def send(self, handle, message):
        context = ssl.create_default_context()
        if self.port == 465:
            connection = self.secure(self.host, self.port, timeout=8, context=context)
        else:
            connection = self.plain(self.host, self.port, timeout=8)
        with connection as client:
            if self.port == 587:
                client.ehlo()
                client.starttls(context=context)
                client.ehlo()
            client.login(self.username, self.password)
            if client.send_message(message):
                raise OSError("Recipient rejected")
