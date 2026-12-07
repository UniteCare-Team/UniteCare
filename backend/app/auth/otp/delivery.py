"""SMS delivery abstraction and real transactional provider implementations for WP5-C Mobile OTP."""

from __future__ import annotations

import base64
import json
import logging
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Protocol

from app.auth.otp.exceptions import SMSDeliveryError

if TYPE_CHECKING:
    from app.core.config import Settings

logger = logging.getLogger(__name__)


# Localized transactional SMS templates (English, Hindi, Bengali).
# Never log rendered OTP bodies.
OTP_SMS_TEMPLATES: dict[str, dict[str, str]] = {
    "en": {
        "login": "Your UniteCare sign-in OTP is {otp}. Valid for {minutes} minutes. Do not share this code.",
        "registration": "Your UniteCare registration OTP is {otp}. Valid for {minutes} minutes. Do not share this code.",
        "phone_change": "Your UniteCare phone update OTP is {otp}. Valid for {minutes} minutes. Do not share this code.",
        "recovery": "Your UniteCare account recovery OTP is {otp}. Valid for {minutes} minutes. Do not share this code.",
        "volunteer_invite": "You have been invited to join {ngo_name} on UniteCare. Use invite code {invite_code} in the UniteCare app.",
    },
    "hi": {
        "login": "आपका UniteCare लॉगिन OTP {otp} है। यह {minutes} मिनट के लिए वैध है। इसे किसी के साथ साझा न करें।",
        "registration": "आपका UniteCare पंजीकरण OTP {otp} है। यह {minutes} मिनट के लिए वैध है। इसे किसी के साथ साझा न करें।",
        "phone_change": "आपका UniteCare फ़ोन अपडेट OTP {otp} है। यह {minutes} मिनट के लिए वैध है। इसे किसी के साथ साझा न करें।",
        "recovery": "आपका UniteCare खाता रिकवरी OTP {otp} है। यह {minutes} मिनट के लिए वैध है। इसे किसी के साथ साझा न करें।",
        "volunteer_invite": "आपको UniteCare पर {ngo_name} से जुड़ने के लिए आमंत्रित किया गया है। UniteCare ऐप में आमंत्रण कोड {invite_code} उपयोग करें।",
    },
    "bn": {
        "login": "আপনার UniteCare সাইন-ইন OTP হল {otp}। এটি {minutes} মিনিটের জন্য বৈধ। এই কোড কারো সাথে শেয়ার করবেন না।",
        "registration": "আপনার UniteCare নিবন্ধন OTP হল {otp}। এটি {minutes} মিনিটের জন্য বৈধ। এই কোড কারো সাথে শেয়ার করবেন না।",
        "phone_change": "আপনার UniteCare ফোন পরিবর্তনের OTP হল {otp}। এটি {minutes} মিনিটের জন্য বৈধ। এই কোড কারো সাথে শেয়ার করবেন না।",
        "recovery": "আপনার UniteCare অ্যাকাউন্ট পুনরুদ্ধার OTP হল {otp}। এটি {minutes} মিনিটের জন্য বৈধ। এই কোড কারো সাথে শেয়ার করবেন না।",
        "volunteer_invite": "আপনাকে UniteCare-এ {ngo_name}-এ যোগদানের জন্য আমন্ত্রণ জানানো হয়েছে। UniteCare অ্যাপে আমন্ত্রণ কোড {invite_code} ব্যবহার করুন।",
    },
}


def render_otp_message(
    *,
    otp: str,
    purpose: str,
    locale: str = "en",
    expiry_minutes: int = 5,
) -> str:
    """Render a localized transactional OTP SMS body."""
    lang = locale.strip().lower()[:2] if locale else "en"
    templates = OTP_SMS_TEMPLATES.get(lang, OTP_SMS_TEMPLATES["en"])
    template = templates.get(purpose, templates["login"])
    return template.format(otp=otp, minutes=expiry_minutes)


def render_invite_message(
    *,
    ngo_name: str,
    invite_code: str,
    locale: str = "en",
) -> str:
    """Render a localized volunteer invitation SMS body."""
    lang = locale.strip().lower()[:2] if locale else "en"
    templates = OTP_SMS_TEMPLATES.get(lang, OTP_SMS_TEMPLATES["en"])
    return templates["volunteer_invite"].format(
        ngo_name=ngo_name,
        invite_code=invite_code,
    )


def _mask_phone_for_log(phone: str) -> str:
    if len(phone) <= 6:
        return "***"
    return f"{phone[:3]}***{phone[-4:]}"


@dataclass(frozen=True, slots=True)
class SMSDeliveryRecord:
    """Recorded SMS transmission metadata."""

    phone: str
    purpose: str
    sent_at: datetime
    # Stored only in-memory for automated tests; never logged to application logs
    otp_code: str
    locale: str = "en"
    message: str | None = None


class SMSDeliveryProvider(Protocol):
    """Protocol for SMS delivery providers."""

    def send_otp(
        self,
        phone: str,
        otp: str,
        purpose: str,
        *,
        locale: str = "en",
    ) -> bool:
        """Transmit the OTP to the specified phone number.

        Raises:
            SMSDeliveryError: If transmission fails, times out, or provider is unconfigured.
        """
        ...


class UnavailableSMSDeliveryProvider:
    """Safe fail-closed delivery provider for production when no SMS vendor is configured."""

    def send_otp(
        self,
        phone: str,
        otp: str,
        purpose: str,
        *,
        locale: str = "en",
    ) -> bool:
        """Fail closed to prevent fake delivery reporting."""
        raise SMSDeliveryError(
            "SMS delivery provider is not configured. Failing closed."
        )


class MockSMSDeliveryProvider:
    """In-memory mock SMS provider for testing and local development.

    Records delivered messages in memory without exposing them in production logs.
    """

    def __init__(
        self,
        *,
        simulate_failure: bool = False,
        simulate_timeout: bool = False,
    ) -> None:
        self.simulate_failure = simulate_failure
        self.simulate_timeout = simulate_timeout
        self.deliveries: list[SMSDeliveryRecord] = []

    def send_otp(
        self,
        phone: str,
        otp: str,
        purpose: str,
        *,
        locale: str = "en",
    ) -> bool:
        """Record the delivery in memory or simulate failure/timeout."""
        if self.simulate_timeout:
            raise SMSDeliveryError("SMS provider timed out while delivering OTP.")
        if self.simulate_failure:
            raise SMSDeliveryError("SMS provider failed to deliver OTP to destination.")

        record = SMSDeliveryRecord(
            phone=phone,
            purpose=purpose,
            sent_at=datetime.now(UTC),
            otp_code=otp,
            locale=locale,
            message=render_otp_message(otp=otp, purpose=purpose, locale=locale),
        )
        self.deliveries.append(record)
        return True

    def send_text(
        self, phone: str, message: str, *, purpose: str = "notification"
    ) -> bool:
        """Record a non-OTP transactional SMS (e.g. volunteer invitation)."""
        if self.simulate_timeout:
            raise SMSDeliveryError("SMS provider timed out while delivering SMS.")
        if self.simulate_failure:
            raise SMSDeliveryError("SMS provider failed to deliver SMS.")
        self.deliveries.append(
            SMSDeliveryRecord(
                phone=phone,
                purpose=purpose,
                sent_at=datetime.now(UTC),
                otp_code="",
                message=message,
            )
        )
        return True

    @property
    def last_otp(self) -> str | None:
        """Retrieve the last recorded OTP code (useful in automated tests)."""
        return self.deliveries[-1].otp_code if self.deliveries else None

    def clear(self) -> None:
        """Clear recorded deliveries."""
        self.deliveries.clear()


class MSG91SMSDeliveryProvider:
    """India DLT-compliant transactional OTP provider using MSG91 v5 API."""

    ENDPOINT = "https://control.msg91.com/api/v5/otp"

    def __init__(
        self,
        *,
        auth_key: str,
        template_id: str,
        sender_id: str | None = None,
        timeout_seconds: float = 5.0,
    ) -> None:
        if not auth_key or not template_id:
            raise SMSDeliveryError(
                "MSG91 requires MSG91_AUTH_KEY and MSG91_TEMPLATE_ID."
            )
        self._auth_key = auth_key
        self._template_id = template_id
        self._sender_id = sender_id
        self._timeout = timeout_seconds

    def send_otp(
        self,
        phone: str,
        otp: str,
        purpose: str,
        *,
        locale: str = "en",
    ) -> bool:
        mobile_digits = phone.lstrip("+")
        payload: dict[str, object] = {
            "template_id": self._template_id,
            "mobile": mobile_digits,
            "otp": otp,
        }
        if self._sender_id:
            payload["sender"] = self._sender_id

        req = urllib.request.Request(
            self.ENDPOINT,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "authkey": self._auth_key,
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                status_code = resp.status
        except TimeoutError as exc:
            logger.error("MSG91 OTP timeout for %s", _mask_phone_for_log(phone))
            raise SMSDeliveryError(
                "SMS provider timed out while delivering OTP."
            ) from exc
        except urllib.error.URLError as exc:
            logger.error(
                "MSG91 OTP transport failure for %s", _mask_phone_for_log(phone)
            )
            raise SMSDeliveryError("SMS provider failed to deliver OTP.") from exc

        if status_code >= 400:
            logger.error(
                "MSG91 OTP HTTP %s for %s", status_code, _mask_phone_for_log(phone)
            )
            raise SMSDeliveryError("SMS provider rejected OTP request.")

        try:
            body = json.loads(raw)
        except ValueError:
            body = {}
        if isinstance(body, dict) and body.get("type") == "error":
            logger.error("MSG91 OTP API error for %s", _mask_phone_for_log(phone))
            raise SMSDeliveryError("SMS provider returned an error delivering OTP.")

        logger.info(
            "MSG91 OTP dispatched phone=%s purpose=%s locale=%s",
            _mask_phone_for_log(phone),
            purpose,
            locale,
        )
        return True


class Fast2SMSSMSDeliveryProvider:
    """India DLT-compliant transactional OTP provider using Fast2SMS bulkV2 API."""

    ENDPOINT = "https://www.fast2sms.com/dev/bulkV2"

    def __init__(
        self,
        *,
        api_key: str,
        sender_id: str | None = None,
        dlt_template_id: str | None = None,
        timeout_seconds: float = 5.0,
    ) -> None:
        if not api_key:
            raise SMSDeliveryError("Fast2SMS requires FAST2SMS_API_KEY.")
        self._api_key = api_key
        self._sender_id = sender_id
        self._dlt_template_id = dlt_template_id
        self._timeout = timeout_seconds

    def send_otp(
        self,
        phone: str,
        otp: str,
        purpose: str,
        *,
        locale: str = "en",
    ) -> bool:
        # Fast2SMS expects 10-digit Indian mobile numbers without +91
        digits = phone.lstrip("+")
        if digits.startswith("91") and len(digits) == 12:
            digits = digits[2:]

        if self._dlt_template_id and self._sender_id:
            payload: dict[str, object] = {
                "route": "dlt",
                "sender_id": self._sender_id,
                "message": self._dlt_template_id,
                "variables_values": otp,
                "numbers": digits,
            }
        else:
            payload = {
                "route": "otp",
                "variables_values": otp,
                "numbers": digits,
            }

        req = urllib.request.Request(
            self.ENDPOINT,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "authorization": self._api_key,
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                status_code = resp.status
        except TimeoutError as exc:
            logger.error("Fast2SMS OTP timeout for %s", _mask_phone_for_log(phone))
            raise SMSDeliveryError(
                "SMS provider timed out while delivering OTP."
            ) from exc
        except urllib.error.URLError as exc:
            logger.error(
                "Fast2SMS OTP transport failure for %s", _mask_phone_for_log(phone)
            )
            raise SMSDeliveryError("SMS provider failed to deliver OTP.") from exc

        if status_code >= 400:
            raise SMSDeliveryError("SMS provider rejected OTP request.")
        try:
            body = json.loads(raw)
        except ValueError:
            body = {}
        if isinstance(body, dict) and body.get("return") is False:
            raise SMSDeliveryError("SMS provider returned an error delivering OTP.")

        logger.info(
            "Fast2SMS OTP dispatched phone=%s purpose=%s locale=%s",
            _mask_phone_for_log(phone),
            purpose,
            locale,
        )
        return True


class TwilioSMSDeliveryProvider:
    """Global transactional SMS provider using Twilio Programmable Messaging REST API."""

    def __init__(
        self,
        *,
        account_sid: str,
        auth_token: str,
        from_number: str | None = None,
        messaging_service_sid: str | None = None,
        timeout_seconds: float = 5.0,
    ) -> None:
        if not account_sid or not auth_token:
            raise SMSDeliveryError(
                "Twilio requires TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN."
            )
        if not from_number and not messaging_service_sid:
            raise SMSDeliveryError(
                "Twilio requires TWILIO_FROM_NUMBER or TWILIO_MESSAGING_SERVICE_SID."
            )
        self._account_sid = account_sid
        self._auth_token = auth_token
        self._from_number = from_number
        self._messaging_service_sid = messaging_service_sid
        self._timeout = timeout_seconds

    def send_otp(
        self,
        phone: str,
        otp: str,
        purpose: str,
        *,
        locale: str = "en",
    ) -> bool:
        body_text = render_otp_message(otp=otp, purpose=purpose, locale=locale)
        form: dict[str, str] = {"To": phone, "Body": body_text}
        if self._messaging_service_sid:
            form["MessagingServiceSid"] = self._messaging_service_sid
        elif self._from_number:
            form["From"] = self._from_number

        url = (
            f"https://api.twilio.com/2010-04-01/Accounts/"
            f"{self._account_sid}/Messages.json"
        )
        basic = base64.b64encode(
            f"{self._account_sid}:{self._auth_token}".encode()
        ).decode("ascii")
        req = urllib.request.Request(
            url,
            data=urllib.parse.urlencode(form).encode("utf-8"),
            headers={
                "Authorization": f"Basic {basic}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as resp:
                status_code = resp.status
        except TimeoutError as exc:
            logger.error("Twilio OTP timeout for %s", _mask_phone_for_log(phone))
            raise SMSDeliveryError(
                "SMS provider timed out while delivering OTP."
            ) from exc
        except urllib.error.URLError as exc:
            logger.error(
                "Twilio OTP transport failure for %s", _mask_phone_for_log(phone)
            )
            raise SMSDeliveryError("SMS provider failed to deliver OTP.") from exc

        if status_code >= 400:
            raise SMSDeliveryError("SMS provider rejected OTP request.")
        logger.info(
            "Twilio OTP dispatched phone=%s purpose=%s locale=%s",
            _mask_phone_for_log(phone),
            purpose,
            locale,
        )
        return True


class AWSSNSSMSDeliveryProvider:
    """Transactional SMS provider using AWS SNS (supports India DLT EntityId & TemplateId)."""

    def __init__(
        self,
        *,
        region_name: str = "ap-south-1",
        aws_access_key_id: str | None = None,
        aws_secret_access_key: str | None = None,
        sender_id: str | None = None,
        dlt_entity_id: str | None = None,
        dlt_template_id: str | None = None,
    ) -> None:
        self._region_name = region_name
        self._aws_access_key_id = aws_access_key_id
        self._aws_secret_access_key = aws_secret_access_key
        self._sender_id = sender_id
        self._dlt_entity_id = dlt_entity_id
        self._dlt_template_id = dlt_template_id

    def send_otp(
        self,
        phone: str,
        otp: str,
        purpose: str,
        *,
        locale: str = "en",
    ) -> bool:
        try:
            import boto3
        except ImportError as exc:
            raise SMSDeliveryError(
                "boto3 is required for AWS SNS SMS delivery."
            ) from exc

        client_kwargs: dict[str, object] = {"region_name": self._region_name}
        if self._aws_access_key_id and self._aws_secret_access_key:
            client_kwargs["aws_access_key_id"] = self._aws_access_key_id
            client_kwargs["aws_secret_access_key"] = self._aws_secret_access_key

        attrs: dict[str, dict[str, str]] = {
            "AWS.SNS.SMS.SMSType": {
                "DataType": "String",
                "StringValue": "Transactional",
            }
        }
        if self._sender_id:
            attrs["AWS.SNS.SMS.SenderID"] = {
                "DataType": "String",
                "StringValue": self._sender_id,
            }
        if self._dlt_entity_id:
            attrs["AWS.MM.SMS.EntityId"] = {
                "DataType": "String",
                "StringValue": self._dlt_entity_id,
            }
        if self._dlt_template_id:
            attrs["AWS.MM.SMS.TemplateId"] = {
                "DataType": "String",
                "StringValue": self._dlt_template_id,
            }

        message = render_otp_message(otp=otp, purpose=purpose, locale=locale)
        try:
            sns = boto3.client("sns", **client_kwargs)
            sns.publish(
                PhoneNumber=phone,
                Message=message,
                MessageAttributes=attrs,
            )
        except Exception as exc:
            logger.error("AWS SNS OTP failure for %s", _mask_phone_for_log(phone))
            raise SMSDeliveryError("AWS SNS failed to deliver OTP.") from exc

        logger.info(
            "AWS SNS OTP dispatched phone=%s purpose=%s locale=%s",
            _mask_phone_for_log(phone),
            purpose,
            locale,
        )
        return True


class TextBeeSMSDeliveryProvider:
    """Transactional SMS provider using the TextBee Android SMS Gateway API."""

    BASE_URL = "https://api.textbee.dev/api/v1"
    ENDPOINT = f"{BASE_URL}/gateway/send-sms"

    def __init__(
        self,
        *,
        api_key: str,
        device_id: str | None = None,
        timeout_seconds: float = 5.0,
    ) -> None:
        cleaned_key = (api_key or "").strip()
        if not cleaned_key:
            raise SMSDeliveryError("TextBee requires TEXTBEE_API_KEY.")
        self._api_key = cleaned_key
        cleaned_device = (device_id or "").strip()
        self._device_id: str | None = cleaned_device or None
        self._timeout = timeout_seconds

    def _dispatch(
        self,
        *,
        phone: str,
        message: str,
        purpose: str,
        locale: str = "en",
    ) -> bool:
        payload: dict[str, object] = {
            "recipients": [phone],
            "message": message,
        }
        if self._device_id is not None:
            payload["deviceId"] = self._device_id

        req = urllib.request.Request(
            self.ENDPOINT,
            data=json.dumps(payload).encode(),
            headers={
                "Content-Type": "application/json",
                "x-api-key": self._api_key,
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                status_code = resp.status
        except TimeoutError as exc:
            logger.error("TextBee SMS timeout for %s", _mask_phone_for_log(phone))
            raise SMSDeliveryError(
                "SMS provider timed out while delivering OTP."
            ) from exc
        except urllib.error.HTTPError as exc:
            logger.error(
                "TextBee SMS HTTP %s for %s",
                exc.code,
                _mask_phone_for_log(phone),
            )
            raise SMSDeliveryError("SMS provider rejected OTP request.") from exc
        except urllib.error.URLError as exc:
            logger.error(
                "TextBee SMS transport failure for %s", _mask_phone_for_log(phone)
            )
            raise SMSDeliveryError("SMS provider failed to deliver OTP.") from exc

        if status_code >= 400:
            logger.error(
                "TextBee SMS HTTP %s for %s", status_code, _mask_phone_for_log(phone)
            )
            raise SMSDeliveryError("SMS provider rejected OTP request.")

        if raw.strip():
            try:
                body = json.loads(raw)
            except ValueError as exc:
                logger.error(
                    "TextBee SMS malformed JSON response for %s",
                    _mask_phone_for_log(phone),
                )
                raise SMSDeliveryError(
                    "SMS provider returned an invalid response."
                ) from exc

            if not isinstance(body, dict):
                logger.error(
                    "TextBee SMS unexpected response shape for %s",
                    _mask_phone_for_log(phone),
                )
                raise SMSDeliveryError("SMS provider returned an invalid response.")

            if body.get("success") is False or body.get("error"):
                logger.error("TextBee SMS API error for %s", _mask_phone_for_log(phone))
                raise SMSDeliveryError("SMS provider returned an error delivering OTP.")

        logger.info(
            "TextBee SMS dispatched phone=%s purpose=%s locale=%s",
            _mask_phone_for_log(phone),
            purpose,
            locale,
        )
        return True

    def send_otp(
        self,
        phone: str,
        otp: str,
        purpose: str,
        *,
        locale: str = "en",
    ) -> bool:
        body_text = render_otp_message(otp=otp, purpose=purpose, locale=locale)
        return self._dispatch(
            phone=phone,
            message=body_text,
            purpose=purpose,
            locale=locale,
        )

    def send_text(
        self,
        phone: str,
        message: str,
        *,
        purpose: str = "notification",
    ) -> bool:
        return self._dispatch(phone=phone, message=message, purpose=purpose)


def build_delivery_provider_from_settings(settings: Settings) -> SMSDeliveryProvider:
    """Resolve the configured SMS delivery provider from centralized settings."""
    name = (settings.otp_delivery_provider or "unavailable").strip().lower()
    if name == "msg91":
        return MSG91SMSDeliveryProvider(
            auth_key=settings.msg91_auth_key or "",
            template_id=settings.msg91_template_id
            or settings.sms_dlt_template_id
            or "",
            sender_id=settings.sms_sender_id,
            timeout_seconds=settings.otp_delivery_timeout_seconds,
        )
    if name == "fast2sms":
        return Fast2SMSSMSDeliveryProvider(
            api_key=settings.fast2sms_api_key or "",
            sender_id=settings.sms_sender_id,
            dlt_template_id=settings.sms_dlt_template_id,
            timeout_seconds=settings.otp_delivery_timeout_seconds,
        )
    if name == "twilio":
        return TwilioSMSDeliveryProvider(
            account_sid=settings.twilio_account_sid or "",
            auth_token=settings.twilio_auth_token or "",
            from_number=settings.twilio_from_number,
            messaging_service_sid=settings.twilio_messaging_service_sid,
            timeout_seconds=settings.otp_delivery_timeout_seconds,
        )
    if name == "aws_sns":
        return AWSSNSSMSDeliveryProvider(
            region_name=settings.aws_sns_region,
            aws_access_key_id=settings.aws_sns_access_key_id,
            aws_secret_access_key=settings.aws_sns_secret_access_key,
            sender_id=settings.sms_sender_id,
            dlt_entity_id=settings.sms_dlt_entity_id,
            dlt_template_id=settings.sms_dlt_template_id,
        )
    if name == "textbee":
        return TextBeeSMSDeliveryProvider(
            api_key=settings.textbee_api_key or "",
            device_id=settings.textbee_device_id,
            timeout_seconds=settings.otp_delivery_timeout_seconds,
        )
    if name == "mock" and not settings.is_production:
        return MockSMSDeliveryProvider()
    return UnavailableSMSDeliveryProvider()


_default_delivery_provider: SMSDeliveryProvider = UnavailableSMSDeliveryProvider()
_delivery_provider_override: bool = False


def get_delivery_provider() -> SMSDeliveryProvider:
    """Return the currently configured SMS delivery provider."""
    return _default_delivery_provider


def is_delivery_provider_overridden() -> bool:
    """Return True when set_delivery_provider has been explicitly invoked."""
    return _delivery_provider_override


def set_delivery_provider(provider: SMSDeliveryProvider) -> None:
    """Set the active SMS delivery provider (used in testing and bootstrapping)."""
    global _default_delivery_provider, _delivery_provider_override
    _default_delivery_provider = provider
    _delivery_provider_override = True


def reset_delivery_provider() -> None:
    """Reset the active SMS delivery provider to the unconfigured fail-closed default."""
    global _default_delivery_provider, _delivery_provider_override
    _default_delivery_provider = UnavailableSMSDeliveryProvider()
    _delivery_provider_override = False
