class SendResult:
    """What a provider said. `ok` decides whether we retry."""

    def __init__(self, ok, provider_id="", error=""):
        self.ok = ok
        self.provider_id = provider_id
        self.error = error[:300]

    def __repr__(self):
        return f"SendResult(ok={self.ok}, id={self.provider_id!r}, error={self.error!r})"


class SmsBackend:
    def send(self, phone, body):
        raise NotImplementedError
