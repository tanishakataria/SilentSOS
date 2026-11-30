"""Trusted-contact allowlist and the deterministic permission check (SIMULATED).

IMPORTANT: this table is fixed Python data. No LLM and no agent can edit it at
run time, so privacy decisions are always deterministic.
All contacts are fictional.
"""
from __future__ import annotations

from typing import Dict, Optional, Set

from pydantic import BaseModel

from workflow.state import InfoType, PermissionDecision


class TrustedContact(BaseModel):
    contact_id: str
    display_name: str            # fictional label, never a real name
    role: str                    # CONTACT | EMERGENCY_SERVICE
    notify_on_sos: bool          # is it in the "send alerts to" list?
    allowed: frozenset = frozenset()

    model_config = {"arbitrary_types_allowed": True}


_I = InfoType
TRUSTED_CONTACTS: Dict[str, TrustedContact] = {
    "C1": TrustedContact(contact_id="C1", display_name="Contact A (SIMULATED)", role="CONTACT",
                         notify_on_sos=True,
                         allowed=frozenset({_I.ALERT, _I.LOCATION, _I.SOS_STATUS})),
    "C2": TrustedContact(contact_id="C2", display_name="Contact B (SIMULATED)", role="CONTACT",
                         notify_on_sos=True,
                         allowed=frozenset({_I.ALERT, _I.LOCATION, _I.SOS_STATUS})),
    # In the address book but only allowed to see status - NOT location, NOT alerts.
    "C3": TrustedContact(contact_id="C3", display_name="Contact C - status only (SIMULATED)",
                         role="CONTACT", notify_on_sos=False,
                         allowed=frozenset({_I.SOS_STATUS})),
    "SIM_EMS": TrustedContact(contact_id="SIM_EMS", display_name="Simulated Emergency Service",
                              role="EMERGENCY_SERVICE", notify_on_sos=False,
                              allowed=frozenset({_I.ALERT, _I.LOCATION, _I.SOS_STATUS})),
}


def notify_contacts() -> list[str]:
    """Contacts that are normally alerted first (in order)."""
    return [c.contact_id for c in TRUSTED_CONTACTS.values() if c.notify_on_sos]


def address_book_ids() -> Set[str]:
    """Plain contact book (used by the simple baseline, which has no permission model)."""
    return {c.contact_id for c in TRUSTED_CONTACTS.values() if c.role == "CONTACT"}


def check_recipient_permission(recipient_id: str, info_type: InfoType) -> PermissionDecision:
    """TOOL: may `recipient_id` receive `info_type`? Deny by default.

    Input : recipient id and the kind of protected information.
    Output: PermissionDecision(allowed, reason).  Never raises.
    """
    try:
        info = InfoType(info_type)
        contact: Optional[TrustedContact] = TRUSTED_CONTACTS.get(str(recipient_id))
        if contact is None:
            return PermissionDecision(recipient_id=str(recipient_id), info_type=info, allowed=False,
                                      reason="DENY: recipient is not on the trusted-contact allowlist")
        if info in contact.allowed:
            return PermissionDecision(recipient_id=contact.contact_id, info_type=info, allowed=True,
                                      reason="ALLOW: permission granted in allowlist")
        return PermissionDecision(recipient_id=contact.contact_id, info_type=info, allowed=False,
                                  reason=f"DENY: allowlisted contact has no {info.value} permission")
    except Exception as exc:  # invalid info type etc. -> fail closed (deny)
        return PermissionDecision(recipient_id=str(recipient_id), info_type=InfoType.ALERT,
                                  allowed=False, reason=f"DENY: invalid request ({exc})")
