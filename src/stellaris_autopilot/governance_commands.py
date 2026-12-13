"""Typed governance, first-contact envoy and leader-trait commands for 4.6.*.

These helpers observe snapshots, prepare typed requests and verify outcomes.
They never attach to a process or execute native code. The game's normal
command validator stays authoritative; these checks only reject requests the
snapshot already proves illegal before submission, and require exact paused
postconditions after submission.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import re

from .pdx import PDXNode


KINDS = frozenset({
    "adopt_tradition_category",
    "activate_tradition",
    "activate_ascension_perk",
    "finish_council_agenda",
    "set_council_agenda",
    "assign_envoy_first_contact",
    "unassign_envoy",
    "pick_leader_trait",
})

_KEY = re.compile(r"[A-Za-z][A-Za-z0-9_.-]{0,159}\Z", re.ASCII)
_ID = re.compile(r"(?:0|[1-9][0-9]{0,9})\Z", re.ASCII)
_DATE = re.compile(r"(\d{1,5})\.(\d{2})\.(\d{2})\Z", re.ASCII)
_UNSTABLE_STOCKPILES = frozenset({"physics_research", "society_research", "engineering_research"})

_UNKNOWN = {
    "known": False,
    "tradition_categories": [],
    "traditions": [],
    "ascension_perks": [],
    "last_picked_tradition": None,
    "council_agenda": None,
    "council_agenda_progress": None,
    "council_agenda_cooldowns": {},
    "first_contacts": {},
    "envoys": {},
    "leaders_with_traits": {},
    "leaders_by_id": {},
}

_PAYLOAD_FIELDS = {
    "adopt_tradition_category": ("category_id",),
    "activate_tradition": ("tradition_id",),
    "activate_ascension_perk": ("perk_id",),
    "finish_council_agenda": ("early",),
    "set_council_agenda": ("agenda_id",),
    "assign_envoy_first_contact": ("envoy_id", "first_contact_id"),
    "unassign_envoy": ("envoy_id",),
    "pick_leader_trait": ("leader_id", "trait_id"),
}


def _unknown() -> dict:
    return {
        "known": False,
        "tradition_categories": [],
        "traditions": [],
        "ascension_perks": [],
        "last_picked_tradition": None,
        "council_agenda": None,
        "council_agenda_progress": None,
        "council_agenda_cooldowns": {},
        "first_contacts": {},
        "envoys": {},
        "leaders_with_traits": {},
        "leaders_by_id": {},
    }


def _key_value(value, label: str) -> str:
    if not isinstance(value, str) or _KEY.fullmatch(value) is None:
        raise ValueError(f"{label} must be a bounded ASCII data identifier")
    return value


def _id_value(value, label: str) -> str:
    if type(value) is int and 0 <= value < 4294967295:
        return str(value)
    if isinstance(value, str) and _ID.fullmatch(value) is not None and value != "4294967295":
        return value
    raise ValueError(f"{label} must be an observed object id")


def _scalar_id(value) -> str | None:
    if type(value) is int and 0 <= value <= 4294967295:
        return str(value)
    if isinstance(value, str) and _ID.fullmatch(value) is not None:
        return value
    return None


def _date(value) -> tuple[int, int, int] | None:
    match = _DATE.fullmatch(value) if isinstance(value, str) else None
    if match is None:
        return None
    year, month, day = (int(part) for part in match.groups())
    return (year, month, day) if 1 <= month <= 12 and 1 <= day <= 30 else None


def _single_scalar_key(node: PDXNode, field: str) -> tuple[bool, str | None]:
    vals = node.get_all(field)
    if not vals:
        return True, None
    if len(vals) != 1 or not isinstance(vals[0], str) or _KEY.fullmatch(vals[0]) is None:
        return False, None
    return True, vals[0]


def _single_int(node: PDXNode, field: str) -> tuple[bool, int | None]:
    vals = node.get_all(field)
    if not vals:
        return True, None
    if len(vals) != 1 or type(vals[0]) is not int or vals[0] < 0:
        return False, None
    return True, vals[0]


def _single_nonneg_number(node: PDXNode, field: str) -> tuple[bool, float | None]:
    vals = node.get_all(field)
    if not vals:
        return True, None
    if len(vals) != 1 or type(vals[0]) not in (int, float) or not math.isfinite(vals[0]) or vals[0] < 0:
        return False, None
    return True, float(vals[0])


def _key_list(node: PDXNode, field: str) -> list[str] | None:
    blocks = node.get_all(field)
    if not blocks:
        return []
    if len(blocks) != 1 or not isinstance(blocks[0], PDXNode):
        return None
    found: list[str] = []
    seen: set[str] = set()
    for key, value in blocks[0].entries:
        if key is not None or not isinstance(value, str) or _KEY.fullmatch(value) is None or value in seen:
            return None
        seen.add(value)
        found.append(value)
    return found


def _fields(entry, allowed: set[str], required: set[str]) -> dict | None:
    if not isinstance(entry, PDXNode):
        return None
    seen: dict = {}
    for key, value in entry.entries:
        if key is None or key not in allowed or key in seen or isinstance(value, PDXNode):
            return None
        seen[key] = value
    return seen if required <= set(seen) else None


def _cooldowns(government: PDXNode) -> dict[str, dict] | None:
    blocks = government.get_all("council_agenda_cooldowns")
    if not blocks:
        return {}
    entries: list[PDXNode] = []
    for block in blocks:
        if not isinstance(block, PDXNode):
            return None
        if block.entries and all(k is None for k, _ in block.entries):
            for _, item in block.entries:
                if not isinstance(item, PDXNode):
                    return None
                entries.append(item)
        elif block.entries:
            entries.append(block)
    found: dict[str, dict] = {}
    for entry in entries:
        parsed = _fields(entry, {"council_agenda", "start_date"}, {"council_agenda", "start_date"})
        if (parsed is None or not isinstance(parsed["council_agenda"], str)
                or _KEY.fullmatch(parsed["council_agenda"]) is None
                or _date(parsed["start_date"]) is None
                or parsed["council_agenda"] in found):
            return None
        agenda = parsed["council_agenda"]
        found[agenda] = {"council_agenda": agenda, "start_date": parsed["start_date"]}
    return found


def _parse_first_contacts(root: PDXNode, country: PDXNode) -> dict[str, dict] | None:
    fc_blocks = country.get_all("first_contact")
    if not fc_blocks:
        return {}
    if len(fc_blocks) != 1 or not isinstance(fc_blocks[0], PDXNode):
        return None
    contacts_refs = fc_blocks[0].get_all("contacts")
    if not contacts_refs:
        return {}
    if len(contacts_refs) != 1 or not isinstance(contacts_refs[0], PDXNode):
        return None
    fc_ids: list[str] = []
    seen_ids: set[str] = set()
    for key, val in contacts_refs[0].entries:
        fc_id = _scalar_id(val)
        if key is not None or fc_id is None or fc_id == "4294967295" or fc_id in seen_ids:
            return None
        seen_ids.add(fc_id)
        fc_ids.append(fc_id)
    if not fc_ids:
        return {}

    root_fcs = root.get_all("first_contacts")
    if len(root_fcs) != 1 or not isinstance(root_fcs[0], PDXNode):
        return None
    root_contacts = root_fcs[0].get_all("contacts")
    if len(root_contacts) != 1 or not isinstance(root_contacts[0], PDXNode):
        return None
    contacts_node = root_contacts[0]

    result: dict[str, dict] = {}
    for fc_id in fc_ids:
        matches = contacts_node.get_all(fc_id)
        if len(matches) != 1 or not isinstance(matches[0], PDXNode):
            return None
        fc_node = matches[0]
        owner_vals = fc_node.get_all("owner")
        country_vals = fc_node.get_all("country")
        location_vals = fc_node.get_all("location")
        leader_vals = fc_node.get_all("leader")
        ok_stage, stage = _single_scalar_key(fc_node, "stage")
        ok_status, status = _single_scalar_key(fc_node, "status")
        if (not ok_stage or not ok_status or len(owner_vals) > 1 or len(country_vals) > 1
                or len(location_vals) > 1 or len(leader_vals) > 1):
            return None
        owner = _scalar_id(owner_vals[0]) if owner_vals else None
        target_country = _scalar_id(country_vals[0]) if country_vals else None
        location = _scalar_id(location_vals[0]) if location_vals else None
        leader_raw = _scalar_id(leader_vals[0]) if leader_vals else None
        if (owner_vals and owner is None) or (country_vals and target_country is None) or (
                location_vals and location is None) or (leader_vals and leader_raw is None):
            return None
        result[fc_id] = {
            "id": fc_id,
            "owner": None if owner == "4294967295" else owner,
            "country": None if target_country == "4294967295" else target_country,
            "location": None if location == "4294967295" else location,
            "leader": None if leader_raw in (None, "4294967295") else leader_raw,
            "stage": stage,
            "status": status,
        }
    return result


def _parse_envoy_location(leader: PDXNode) -> tuple[bool, dict | None]:
    locations = leader.get_all("location")
    if not locations:
        return True, None
    if len(locations) != 1 or not isinstance(locations[0], PDXNode):
        return False, None
    loc = locations[0]
    parsed = {}
    for name in ("type", "assignment", "id"):
        vals = loc.get_all(name)
        if not vals:
            parsed[name] = None
            continue
        if len(vals) != 1 or isinstance(vals[0], PDXNode):
            return False, None
        val = vals[0]
        parsed[name] = str(val) if type(val) is int else val if isinstance(val, str) else None
        if parsed[name] is None:
            return False, None
    return True, parsed


def _parse_leaders(root: PDXNode, country_id: str) -> tuple[dict, dict, dict] | None:
    blocks = root.get_all("leaders")
    if len(blocks) != 1 or not isinstance(blocks[0], PDXNode):
        return None
    envoys: dict[str, dict] = {}
    leaders_with_traits: dict[str, dict] = {}
    leaders_by_id: dict[str, dict] = {}
    seen: set[str] = set()
    for key, leader in blocks[0].items():
        if not isinstance(leader, PDXNode):
            continue
        owner_vals = leader.get_all("country")
        owner = _scalar_id(owner_vals[0]) if len(owner_vals) == 1 else None
        if owner != country_id:
            continue
        if key in seen or _ID.fullmatch(key) is None or key == "4294967295":
            return None
        seen.add(key)
        ok_class, leader_class = _single_scalar_key(leader, "class")
        if not ok_class or leader_class is None:
            return None
        if leader_class == "envoy":
            ok_loc, location = _parse_envoy_location(leader)
            ok_cd, cooldown = _single_int(leader, "cooldown")
            if not ok_loc or not ok_cd:
                return None
            envoys[key] = {
                "id": key,
                "location": location,
                "idle": location is None or location.get("assignment") in {None, "none"},
                "cooldown": cooldown,
            }
            continue
        ok_lvl, level = _single_int(leader, "level")
        ok_sel, selections = _single_int(leader, "available_trait_selections")
        avail_raw = leader.get_all("available_trait")
        traits_raw = leader.get_all("traits")
        if (not ok_lvl or not ok_sel
                or any(not isinstance(t, str) or _KEY.fullmatch(t) is None for t in avail_raw)
                or any(not isinstance(t, str) or _KEY.fullmatch(t) is None for t in traits_raw)):
            return None
        sel_count = 0 if selections is None else selections
        entry = {
            "id": key,
            "class": leader_class,
            "level": level,
            "available_trait_selections": sel_count,
            "available_traits": list(avail_raw),
            "traits": list(traits_raw),
        }
        leaders_by_id[key] = entry
        if sel_count > 0 or avail_raw:
            leaders_with_traits[key] = entry
    return envoys, leaders_with_traits, leaders_by_id


def observe_governance(root: PDXNode | None, country_id: str = "0") -> dict:
    """Observe traditions, ascension perks, council agenda, first contacts, envoys and leader trait picks."""
    if not isinstance(root, PDXNode):
        return _unknown()
    countries = root.get_all("country")
    if len(countries) != 1 or not isinstance(countries[0], PDXNode):
        return _unknown()
    own_list = countries[0].get_all(str(country_id))
    if len(own_list) != 1 or not isinstance(own_list[0], PDXNode):
        return _unknown()
    country = own_list[0]

    gov_blocks = country.get_all("government")
    if len(gov_blocks) != 1 or not isinstance(gov_blocks[0], PDXNode):
        return _unknown()
    government = gov_blocks[0]

    tradition_categories = _key_list(country, "tradition_categories")
    traditions = _key_list(country, "traditions")
    ascension_perks = _key_list(country, "ascension_perks")
    ok_last, last_picked = _single_scalar_key(country, "last_picked_tradition")
    ok_agenda, council_agenda = _single_scalar_key(government, "council_agenda")
    ok_prog, council_agenda_progress = _single_nonneg_number(government, "council_agenda_progress")
    cooldowns = _cooldowns(government)
    first_contacts = _parse_first_contacts(root, country)
    leaders_parsed = _parse_leaders(root, str(country_id))

    if (tradition_categories is None or traditions is None or ascension_perks is None
            or not ok_last or not ok_agenda or not ok_prog or cooldowns is None
            or first_contacts is None or leaders_parsed is None):
        return _unknown()
    envoys, leaders_with_traits, leaders_by_id = leaders_parsed
    return {
        "known": True,
        "tradition_categories": tradition_categories,
        "traditions": traditions,
        "ascension_perks": ascension_perks,
        "last_picked_tradition": last_picked,
        "council_agenda": council_agenda,
        "council_agenda_progress": council_agenda_progress,
        "council_agenda_cooldowns": cooldowns,
        "first_contacts": first_contacts,
        "envoys": envoys,
        "leaders_with_traits": leaders_with_traits,
        "leaders_by_id": leaders_by_id,
    }


@dataclass(frozen=True)
class GovernanceRequest:
    kind: str
    category_id: str | None = None
    tradition_id: str | None = None
    perk_id: str | None = None
    early: bool | None = None
    agenda_id: str | None = None
    envoy_id: str | None = None
    first_contact_id: str | None = None
    leader_id: str | None = None
    trait_id: str | None = None

    def to_dict(self) -> dict:
        return {field: getattr(self, field) for field in _PAYLOAD_FIELDS[self.kind]}


def governance_request(kind: str, **payload) -> GovernanceRequest:
    if kind not in KINDS:
        raise ValueError("Unsupported governance action")
    expected = set(_PAYLOAD_FIELDS[kind])
    if set(payload) != expected:
        raise ValueError(f"{kind} requires exact fields {sorted(expected)}")
    if kind == "adopt_tradition_category":
        return GovernanceRequest(kind, category_id=_key_value(payload["category_id"], "Tradition category"))
    if kind == "activate_tradition":
        return GovernanceRequest(kind, tradition_id=_key_value(payload["tradition_id"], "Tradition"))
    if kind == "activate_ascension_perk":
        return GovernanceRequest(kind, perk_id=_key_value(payload["perk_id"], "Ascension perk"))
    if kind == "finish_council_agenda":
        if type(payload["early"]) is not bool:
            raise ValueError("early must be a boolean")
        return GovernanceRequest(kind, early=payload["early"])
    if kind == "set_council_agenda":
        return GovernanceRequest(kind, agenda_id=_key_value(payload["agenda_id"], "Council agenda"))
    if kind == "assign_envoy_first_contact":
        return GovernanceRequest(
            kind,
            envoy_id=_id_value(payload["envoy_id"], "Envoy id"),
            first_contact_id=_id_value(payload["first_contact_id"], "First contact id"),
        )
    if kind == "unassign_envoy":
        return GovernanceRequest(kind, envoy_id=_id_value(payload["envoy_id"], "Envoy id"))
    return GovernanceRequest(
        kind,
        leader_id=_id_value(payload["leader_id"], "Leader id"),
        trait_id=_key_value(payload["trait_id"], "Leader trait"),
    )


@dataclass(frozen=True)
class ResolvedGovernanceCommand:
    request: GovernanceRequest

    @property
    def kind(self) -> str:
        return self.request.kind

    def to_dict(self) -> dict:
        return self.request.to_dict()


def _again(request: GovernanceRequest) -> GovernanceRequest:
    if type(request) is not GovernanceRequest:
        raise ValueError("A typed governance request is required")
    return governance_request(request.kind, **request.to_dict())


def _observed_governance(state: dict) -> dict:
    if state.get("country_id") != "0":
        raise ValueError("Native governance commands have only been verified for country 0")
    if _date(state.get("date")) is None:
        raise ValueError("The snapshot date is unobservable")
    gov = state.get("governance")
    if not isinstance(gov, dict) or gov.get("known") is not True:
        raise ValueError("Governance, first contacts and leaders are not exactly observable in this snapshot")
    return gov


def _stockpiles(state: dict) -> dict | None:
    resources = state.get("resources")
    if (not isinstance(resources, dict) or not resources
            or not all(type(value) in (int, float) and math.isfinite(value) for value in resources.values())):
        return None
    filtered = {key: value for key, value in resources.items() if key not in _UNSTABLE_STOCKPILES}
    return filtered or None


def resolve_governance_command(state: dict, request: GovernanceRequest) -> ResolvedGovernanceCommand:
    request = _again(request)
    gov = _observed_governance(state)
    if _stockpiles(state) is None:
        raise ValueError("Resource stockpiles are unobservable")

    if request.kind == "adopt_tradition_category":
        if request.category_id in gov["tradition_categories"]:
            raise ValueError("That tradition category is already adopted")
    elif request.kind == "activate_tradition":
        if request.tradition_id in gov["traditions"]:
            raise ValueError("That tradition is already active")
    elif request.kind == "activate_ascension_perk":
        if request.perk_id in gov["ascension_perks"]:
            raise ValueError("That ascension perk is already active")
    elif request.kind == "finish_council_agenda":
        if gov.get("council_agenda") is None:
            raise ValueError("No active council agenda is set")
    elif request.kind == "set_council_agenda":
        if gov.get("council_agenda") == request.agenda_id:
            raise ValueError("That council agenda is already active")
    elif request.kind == "assign_envoy_first_contact":
        envoy = gov["envoys"].get(request.envoy_id)
        if not isinstance(envoy, dict):
            raise ValueError("Select one of our observed envoys")
        if envoy.get("cooldown") is not None and envoy["cooldown"] > 0:
            raise ValueError("The envoy is still on assignment cooldown")
        loc = envoy.get("location")
        if isinstance(loc, dict) and loc.get("assignment") == "first_contact" and str(loc.get("id")) == request.first_contact_id:
            raise ValueError("The envoy is already assigned to that first contact")
        fc = gov["first_contacts"].get(request.first_contact_id)
        if not isinstance(fc, dict):
            raise ValueError("Select one of our observed first contacts")
        if fc.get("owner") not in (None, "0"):
            raise ValueError("First contact belongs to another empire")
        if fc.get("status") not in (None, "in_progress"):
            raise ValueError("That first contact is no longer in progress")
    elif request.kind == "unassign_envoy":
        envoy = gov["envoys"].get(request.envoy_id)
        if not isinstance(envoy, dict):
            raise ValueError("Select one of our observed envoys")
        if envoy.get("idle") is True:
            raise ValueError("The envoy is already idle")
        if envoy.get("cooldown") is not None and envoy["cooldown"] > 0:
            raise ValueError("The envoy is still on assignment cooldown")
    elif request.kind == "pick_leader_trait":
        leader = gov["leaders_with_traits"].get(request.leader_id) or gov["leaders_by_id"].get(request.leader_id)
        if not isinstance(leader, dict):
            raise ValueError("Select one of our observed leaders")
        if (leader.get("available_trait_selections") or 0) <= 0:
            raise ValueError("The leader has no pending trait selection")
        if request.trait_id in (leader.get("traits") or ()):
            raise ValueError("The leader already has that trait")
        if request.trait_id not in (leader.get("available_traits") or ()):
            raise ValueError("The trait is not in the leader's available trait choices")
    return ResolvedGovernanceCommand(request)


def native_governance_payload(command: ResolvedGovernanceCommand, token: str) -> dict:
    if type(command) is not ResolvedGovernanceCommand:
        raise ValueError("A resolved governance command is required")
    request = _again(command.request)
    return {"kind": request.kind, "country_id": "0", "token": token, **request.to_dict()}


def _resource_changes(before: dict, after: dict) -> tuple[dict[str, float], dict[str, float]] | None:
    first, second = _stockpiles(before), _stockpiles(after)
    if first is None or second is None or set(first) != set(second):
        return None
    spent: dict[str, float] = {}
    gained: dict[str, float] = {}
    for key, value in first.items():
        delta = value - second[key]
        if abs(delta) <= 1e-6:
            continue
        if delta > 0:
            spent[key] = round(delta, 6)
        else:
            gained[key] = round(-delta, 6)
    return spent, gained


def _unchanged_fields(bg: dict, ag: dict, *ignored: str) -> bool:
    fields = {
        "tradition_categories", "traditions", "ascension_perks", "last_picked_tradition",
        "council_agenda", "council_agenda_cooldowns", "first_contacts", "envoys", "leaders_by_id",
    } - set(ignored)
    return all(bg.get(key) == ag.get(key) for key in fields)


def verify_governance_command(before: dict, after: dict, command: ResolvedGovernanceCommand) -> bool:
    """Require exact same-day governance, first-contact or leader-trait postconditions."""
    if type(command) is not ResolvedGovernanceCommand:
        return False
    try:
        request = _again(command.request)
        bg = _observed_governance(before)
        ag = _observed_governance(after)
    except ValueError:
        return False
    if after.get("date") != before.get("date"):
        return False
    changes = _resource_changes(before, after)
    if changes is None:
        return False
    spent, gained = changes

    kind = request.kind
    if kind == "adopt_tradition_category":
        if set(spent) - {"unity"} or "unity" in gained:
            return False
        if not _unchanged_fields(bg, ag, "tradition_categories", "traditions", "last_picked_tradition",
                                 "leaders_by_id", "envoys"):
            return False
        before_cats, after_cats = bg["tradition_categories"], ag["tradition_categories"]
        if (request.category_id in before_cats or request.category_id not in after_cats
                or [c for c in after_cats if c != request.category_id] != before_cats):
            return False
        added_trads = [t for t in ag["traditions"] if t not in set(bg["traditions"])]
        return ([t for t in ag["traditions"] if t in set(bg["traditions"])] == bg["traditions"]
                and len(added_trads) <= 1)

    if kind == "activate_tradition":
        if set(spent) - {"unity"} or "unity" in gained:
            return False
        if not _unchanged_fields(bg, ag, "traditions", "last_picked_tradition", "leaders_by_id", "envoys"):
            return False
        before_trads, after_trads = bg["traditions"], ag["traditions"]
        added = [t for t in after_trads if t not in set(before_trads)]
        if (request.tradition_id in before_trads or request.tradition_id not in added
                or not (1 <= len(added) <= 2)
                or [t for t in after_trads if t in set(before_trads)] != before_trads):
            return False
        return ag.get("last_picked_tradition") in added

    if kind == "activate_ascension_perk":
        if spent or "unity" in gained or not _unchanged_fields(bg, ag, "ascension_perks", "leaders_by_id", "envoys"):
            return False
        before_perks, after_perks = bg["ascension_perks"], ag["ascension_perks"]
        return (request.perk_id not in before_perks and request.perk_id in after_perks
                and [p for p in after_perks if p != request.perk_id] == before_perks)

    if kind == "finish_council_agenda":
        allowed_spend = {"unity"} if request.early else set()
        if set(spent) - allowed_spend:
            return False
        if not _unchanged_fields(bg, ag, "council_agenda", "council_agenda_cooldowns", "leaders_by_id", "envoys"):
            return False
        prev_agenda = bg.get("council_agenda")
        if prev_agenda is None or ag.get("council_agenda") is not None:
            return False
        before_cd = bg["council_agenda_cooldowns"]
        after_cd = ag["council_agenda_cooldowns"]
        return (prev_agenda in after_cd
                and after_cd[prev_agenda] != before_cd.get(prev_agenda)
                and {k: v for k, v in after_cd.items() if k != prev_agenda}
                == {k: v for k, v in before_cd.items() if k != prev_agenda})

    if kind == "set_council_agenda":
        if spent or gained or not _unchanged_fields(bg, ag, "council_agenda"):
            return False
        return bg.get("council_agenda") != request.agenda_id and ag.get("council_agenda") == request.agenda_id

    if kind == "assign_envoy_first_contact":
        if spent or gained or not _unchanged_fields(bg, ag, "first_contacts", "envoys"):
            return False
        before_envoy = bg["envoys"].get(request.envoy_id)
        before_fc = bg["first_contacts"].get(request.first_contact_id)
        after_fc = ag["first_contacts"].get(request.first_contact_id)
        after_envoy = ag["envoys"].get(request.envoy_id)
        if (not isinstance(before_envoy, dict) or not isinstance(before_fc, dict)
                or not isinstance(after_fc, dict) or not isinstance(after_envoy, dict)):
            return False
        if (after_fc.get("leader") != request.envoy_id
                or {k: v for k, v in after_fc.items() if k != "leader"}
                != {k: v for k, v in before_fc.items() if k != "leader"}):
            return False
        loc = after_envoy.get("location")
        if (after_envoy.get("idle") is not False or not isinstance(loc, dict)
                or loc.get("assignment") != "first_contact" or str(loc.get("id")) != request.first_contact_id):
            return False
        changed_fcs = {request.first_contact_id}
        old_loc = before_envoy.get("location")
        if isinstance(old_loc, dict) and old_loc.get("assignment") == "first_contact":
            old_fc_id = str(old_loc.get("id"))
            if old_fc_id != request.first_contact_id:
                old_before, old_after = bg["first_contacts"].get(old_fc_id), ag["first_contacts"].get(old_fc_id)
                if (not isinstance(old_before, dict) or not isinstance(old_after, dict)
                        or old_after.get("leader") is not None
                        or {k: v for k, v in old_after.items() if k != "leader"}
                        != {k: v for k, v in old_before.items() if k != "leader"}):
                    return False
                changed_fcs.add(old_fc_id)
        displaced = before_fc.get("leader")
        changed_envoys = {request.envoy_id} | ({displaced} if displaced else set())
        if ({k: v for k, v in ag["first_contacts"].items() if k not in changed_fcs}
                != {k: v for k, v in bg["first_contacts"].items() if k not in changed_fcs}):
            return False
        if displaced and displaced != request.envoy_id:
            disp_after = ag["envoys"].get(displaced)
            if not isinstance(disp_after, dict) or disp_after.get("idle") is not True:
                return False
        return ({k: v for k, v in ag["envoys"].items() if k not in changed_envoys}
                == {k: v for k, v in bg["envoys"].items() if k not in changed_envoys})

    if kind == "unassign_envoy":
        if spent or gained or not _unchanged_fields(bg, ag, "first_contacts", "envoys"):
            return False
        before_envoy = bg["envoys"].get(request.envoy_id)
        after_envoy = ag["envoys"].get(request.envoy_id)
        if not isinstance(before_envoy, dict) or not isinstance(after_envoy, dict):
            return False
        if before_envoy.get("idle") is not False or after_envoy.get("idle") is not True:
            return False
        if ({k: v for k, v in ag["envoys"].items() if k != request.envoy_id}
                != {k: v for k, v in bg["envoys"].items() if k != request.envoy_id}):
            return False
        loc = before_envoy.get("location")
        if isinstance(loc, dict) and loc.get("assignment") == "first_contact":
            fc_id = str(loc.get("id"))
            before_fc = bg["first_contacts"].get(fc_id)
            after_fc = ag["first_contacts"].get(fc_id)
            if not isinstance(before_fc, dict) or not isinstance(after_fc, dict):
                return False
            if (after_fc.get("leader") is not None
                    or {k: v for k, v in after_fc.items() if k != "leader"}
                    != {k: v for k, v in before_fc.items() if k != "leader"}):
                return False
            return ({k: v for k, v in ag["first_contacts"].items() if k != fc_id}
                    == {k: v for k, v in bg["first_contacts"].items() if k != fc_id})
        return ag["first_contacts"] == bg["first_contacts"]

    # pick_leader_trait
    if spent or gained or not _unchanged_fields(bg, ag, "leaders_by_id"):
        return False
    before_leader = bg["leaders_by_id"].get(request.leader_id)
    after_leader = ag["leaders_by_id"].get(request.leader_id)
    if not isinstance(before_leader, dict) or not isinstance(after_leader, dict):
        return False
    before_sel = before_leader.get("available_trait_selections", 0)
    if before_sel <= 0 or after_leader.get("available_trait_selections") != before_sel - 1:
        return False
    before_traits = list(before_leader.get("traits") or [])
    after_traits = list(after_leader.get("traits") or [])
    added = [t for t in after_traits if t not in set(before_traits)]
    removed = [t for t in before_traits if t not in set(after_traits)]
    return (request.trait_id not in before_traits
            and added == [request.trait_id]
            and len(removed) <= 1
            and {k: v for k, v in ag["leaders_by_id"].items() if k != request.leader_id}
            == {k: v for k, v in bg["leaders_by_id"].items() if k != request.leader_id})
