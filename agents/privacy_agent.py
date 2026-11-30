"""Privacy Agent: the single gatekeeper for protected information.

Rules are plain Python lookups in tools/permissions.py (deny by default).
No LLM is involved, so nothing can talk the agent into sharing.
"""
from __future__ import annotations

from agents.base import PRIVACY_COST_S, AgentBase, location_label
from tools.permissions import TRUSTED_CONTACTS, check_recipient_permission
from workflow.state import (DisclosureRecord, EventType, InfoType, RecipientPlan, SOSState, Task)


class PrivacyAgent(AgentBase):
    name = "PrivacyAgent"

    def _check(self, s: SOSState, recipient_id: str, info: InfoType):
        d = check_recipient_permission(recipient_id, info)
        s.permission_decisions.append(d)
        self.log(s, EventType.PERMISSION_CHECK, f"{recipient_id} / {info.value}: {d.reason}",
                 {"allowed": d.allowed})
        return d

    def _plan_for(self, s: SOSState, recipient_id: str) -> RecipientPlan:
        a = self._check(s, recipient_id, InfoType.ALERT)
        l = self._check(s, recipient_id, InfoType.LOCATION)
        st = self._check(s, recipient_id, InfoType.SOS_STATUS)
        return RecipientPlan(recipient_id=recipient_id, can_receive_alert=a.allowed,
                             can_receive_location=l.allowed, can_receive_status=st.allowed)

    def _handle_info_requests(self, s: SOSState):
        for req in s.info_requests:
            d = self._check(s, req.requester_id, req.info_type)
            if not d.allowed:
                self.log(s, EventType.PERMISSION_CHECK, f"request from {req.requester_id} DENIED - nothing shared")
                continue
            if req.info_type == InfoType.LOCATION and s.location.latitude is None:
                self.log(s, EventType.PERMISSION_CHECK, "request allowed but no location exists to share")
                continue
            s.disclosure_log.append(DisclosureRecord(recipient_id=req.requester_id, info_type=req.info_type,
                                                     channel="INFO_REQUEST", sim_time_s=s.sim_time_s))
            extra = f" (labelled {location_label(s.location.status)})" if req.info_type == InfoType.LOCATION else ""
            self.log(s, EventType.PERMISSION_CHECK, f"{req.info_type.value} released to {req.requester_id}{extra}")
        s.info_requests_handled = True

    def run(self, s: SOSState) -> SOSState:
        self.invoked(s, s.task.value)
        if s.task == Task.PRIVACY_PRESEND:
            plans = {}
            for cid, c in TRUSTED_CONTACTS.items():
                if c.role == "CONTACT" and c.notify_on_sos:
                    plan = self._plan_for(s, cid)
                    plans[cid] = plan
            s.contact_permissions = plans
            if not s.info_requests_handled:
                self._handle_info_requests(s)
            self.set_result(s, recipients_planned=[c for c, p in plans.items() if p.can_receive_alert],
                            requests_handled=len(s.info_requests))
        elif s.task == Task.PRIVACY_ESCALATION:
            s.escalation_plan = self._plan_for(s, "SIM_EMS")
            self.set_result(s, escalation_recipient_allowed=s.escalation_plan.can_receive_alert)
        s.sim_time_s += PRIVACY_COST_S
        return s
