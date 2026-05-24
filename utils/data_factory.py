import uuid

try:
    from faker import Faker
    _faker = Faker()
    _HAS_FAKER = True
except Exception:  # noqa: BLE001
    _faker = None
    _HAS_FAKER = False


class DataFactory:
    @staticmethod
    def unique_email(prefix: str = "user") -> str:
        return f"{prefix}+{uuid.uuid4().hex[:8]}@example.com"

    @staticmethod
    def valid_user(first_name: str = "John", last_name: str = "Doe") -> dict:
        return {
            "firstName": first_name,
            "lastName": last_name,
            "email": DataFactory.unique_email(),
            "password": "Test@1234",
            "confirmPassword": "Test@1234",
        }

    @staticmethod
    def weak_passwords() -> list[str]:
        return ["password", "12345678", "abc", "PASSWORD1", "Test1234"]

    @staticmethod
    def xss_payloads() -> list[str]:
        return [
            "<script>alert(1)</script>",
            "<img src=x onerror=alert(1)>",
            "javascript:alert(1)",
        ]

    @staticmethod
    def sql_injection_payloads() -> list[str]:
        return [
            "' OR '1'='1",
            "'; DROP TABLE users;--",
            '" OR ""="',
        ]


# ─────────────────────────────────────────────────────────────────────────
# Registration payloads — used by SCRUM-41 tests.
# ─────────────────────────────────────────────────────────────────────────

def build_valid_registration_payload() -> dict:
    """Realistic, schema-valid registration payload."""
    if _HAS_FAKER:
        first = _faker.first_name()
        last = _faker.last_name()
        username = (_faker.user_name() + uuid.uuid4().hex[:4]).lower()
        display = f"{first} {last}"
        email = f"{username}@example.com"
        dob = _faker.date_of_birth(minimum_age=18, maximum_age=80).isoformat()
    else:
        suffix = uuid.uuid4().hex[:6]
        first, last = "Jane", "Doe"
        username = f"jane_doe_{suffix}"
        display = "Jane Doe"
        email = f"jane.doe+{suffix}@example.com"
        dob = "1990-01-01"

    password = "ValidP@ss123"
    return {
        "first_name": first,
        "last_name": last,
        "username": username,
        "display_name": display,
        "email": email,
        "dob": dob,
        "password": password,
        "confirm_password": password,
        "accept_terms": True,
    }


def build_invalid_registration_payload() -> dict:
    """Empty / malformed values designed to trip server-side validation."""
    return {
        "first_name": "",
        "last_name": "",
        "username": "",
        "display_name": "",
        "email": "not-an-email",
        "dob": "not-a-date",
        "password": "abc",                 # too short
        "confirm_password": "different",   # mismatch
        "accept_terms": False,
    }


def build_boundary_registration_payload() -> dict:
    """Extreme but legal values — exercises max-length / unicode handling."""
    long_local = "a" * 64
    long_domain = "b" * 60 + ".example.com"
    return {
        "first_name": "A" * 100,
        "last_name": "B" * 100,
        "username": "u" * 30,
        "display_name": "Zoë-Ωμέγα " + ("✓" * 20),
        "email": f"{long_local}@{long_domain}",
        "dob": "1900-01-01",
        "password": "P@ss" + "w" * 60 + "1",   # ~64 chars
        "confirm_password": "P@ss" + "w" * 60 + "1",
        "accept_terms": True,
    }


# ─────────────────────────────────────────────────────────────────────────
# User-profile payloads — used by SCRUM-7 tests.
# ─────────────────────────────────────────────────────────────────────────

def get_valid_profile_data() -> dict:
    if _HAS_FAKER:
        return {
            "full_name": _faker.name(),
            "email": _faker.unique.email(),
            "phone": "+15555550123",
            "bio": _faker.sentence(nb_words=10),
        }
    return {
        "full_name": "Jane Doe",
        "email": DataFactory.unique_email("jane"),
        "phone": "+15555550123",
        "bio": "Loves automation and a tidy locator strategy.",
    }


def get_invalid_profile_data() -> dict:
    return {
        "full_name": "",
        "email": "not-an-email",
        "phone": "abc",
        "bio": "<script>alert(1)</script>",
    }


def get_boundary_profile_data() -> dict:
    return {
        "full_name_max_length": "A" * 100,
        "email_max_length": ("e" * 64) + "@example.com",
        "phone_max_length": "+1" + ("9" * 15),
        "bio_max_length": "x" * 500,
    }


# ─────────────────────────────────────────────────────────────────────────
# Login data — used by SCRUM-42 tests.
# ─────────────────────────────────────────────────────────────────────────

class LoginDataFactory:
    """
    Source of credentials for the Login Screen tests.

    Tests use both class-style (``LoginDataFactory.valid()``) and
    instance-style (``LoginDataFactory().valid_credentials()``) calls, so
    every accessor exists in both flavours.
    """

    # Static-style accessors -------------------------------------------------

    @staticmethod
    def valid() -> dict:
        return {
            "username": "qa.user@example.com",
            "email": "qa.user@example.com",
            "password": "ValidP@ss123",
        }

    @staticmethod
    def invalid() -> dict:
        return {
            "username": "",
            "email": "not-an-email",
            "password": "x",
        }

    @staticmethod
    def boundary() -> dict:
        return {
            "username": "u" * 256,
            "email": ("e" * 64) + "@example.com",
            "password": "P@ss" + ("w" * 60) + "1",
        }

    # Instance-style aliases the SCRUM-42 test calls directly --------------

    def valid_credentials(self) -> dict:
        return self.valid()

    def invalid_credentials(self) -> dict:
        return self.invalid()

    def boundary_credentials(self) -> dict:
        return self.boundary()
