import json
import urllib.error
import urllib.parse
import urllib.request

from django.conf import settings

from .base import SendResult, SmsBackend

ENDPOINT = "http://api.sparrowsms.com/v2/sms/"


class SparrowBackend(SmsBackend):
    """Sparrow SMS, the common Nepali gateway.

    ponytail: urllib rather than requests, because this is one POST and the
    project has no other HTTP client. Swap to requests if retries or connection
    pooling ever matter.
    """

    def send(self, phone, body):
        token = getattr(settings, "SPARROW_TOKEN", "")
        sender = getattr(settings, "SPARROW_FROM", "")
        if not token:
            return SendResult(False, error="SPARROW_TOKEN is not set.")

        # Sparrow wants a local 10-digit number, not E.164.
        local = phone.replace("+977", "").lstrip("0")

        payload = urllib.parse.urlencode(
            {"token": token, "from": sender, "to": local, "text": body}
        ).encode()

        try:
            with urllib.request.urlopen(ENDPOINT, payload, timeout=15) as response:
                data = json.loads(response.read().decode() or "{}")
        except urllib.error.HTTPError as e:
            return SendResult(False, error=f"HTTP {e.code}: {e.read().decode()[:200]}")
        except Exception as e:  # network, timeout, bad JSON
            return SendResult(False, error=str(e))

        # Sparrow returns response_code 200 on success.
        if str(data.get("response_code")) == "200":
            return SendResult(True, provider_id=str(data.get("message_id", "")))
        return SendResult(False, error=str(data)[:300])
