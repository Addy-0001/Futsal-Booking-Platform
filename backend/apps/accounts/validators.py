import phonenumbers
from django.core.exceptions import ValidationError

# ponytail: Nepal only. Widen by making this a setting when a second country ships.
REGION = "NP"

MOBILE_TYPES = (
    phonenumbers.PhoneNumberType.MOBILE,
    phonenumbers.PhoneNumberType.FIXED_LINE_OR_MOBILE,
)


def normalize_phone(raw):
    """Parse a Nepali number and return it in E.164. Raises ValidationError.

    Rejects landlines: OTP is delivered by SMS, so a non-mobile number can never
    complete signup. Better to fail at the door than at the OTP step.
    """
    if not raw or not raw.strip():
        raise ValidationError("Phone number is required.")

    try:
        parsed = phonenumbers.parse(raw.strip(), REGION)
    except phonenumbers.NumberParseException:
        raise ValidationError("Enter a valid Nepali phone number.")

    if not phonenumbers.is_valid_number(parsed):
        raise ValidationError("Enter a valid Nepali phone number.")

    if phonenumbers.region_code_for_number(parsed) != REGION:
        raise ValidationError("Only Nepali (+977) numbers are supported right now.")

    if phonenumbers.number_type(parsed) not in MOBILE_TYPES:
        raise ValidationError("Enter a mobile number. Landlines cannot receive the SMS code.")

    return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)


def validate_phone(value):
    normalize_phone(value)
