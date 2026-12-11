from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field, SecretStr, StringConstraints

from backend.schemas.common import Input


Phone = Annotated[str, StringConstraints(pattern=r"^1[0-9]{10}$")]


class PhoneInput(Input):
    phone: Phone


class Login(PhoneInput):
    password: SecretStr = Field(min_length=8, max_length=128)


class Register(Login):
    role: Literal["tenant", "landlord"]
    code: str = Field(pattern=r"^[0-9]{6}$")


class PersonalInfo(Input):
    display_name: str = Field(min_length=1, max_length=40)
    avatar_key: str | None = Field(default=None, max_length=128)


class PasswordChange(Input):
    current_password: SecretStr = Field(min_length=8, max_length=128)
    new_password: SecretStr = Field(min_length=8, max_length=128)


class Profile(Input):
    budget_max: Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=2)]
    district: str | None = Field(default=None, max_length=64)
    lease_months: int | None = Field(default=None, ge=1, le=120)
    allow_pet: bool = False
    commute_location: str | None = Field(default=None, max_length=128)
