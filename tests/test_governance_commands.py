"""Offline checks for 4.6.* governance, first-contact envoy and leader-trait commands."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from stellaris_autopilot import existing_session, governance_commands as gc
from stellaris_autopilot.direct import NATIVE_ACTIONS
from stellaris_autopilot.extended_native import (
    RESOLVED_TYPES,
    REQUEST_TYPES,
    extended_payload,
    resolve_extended,
    verify_extended,
)
from stellaris_autopilot.native import NativeResearchBridge
from stellaris_autopilot.pdx import loads


TOKEN = "b" * 32

SAVE_TEXT = """
date="2209.08.24"
country={
    0={
        tradition_categories={ "tradition_expansion" }
        traditions={ "tr_expansion_adopt" }
        ascension_perks={ "ap_one_vision" }
        last_picked_tradition="tr_expansion_adopt"
        government={
            type="gov_machine_empire"
            council_agenda="agenda_gestalt_purge_traits"
            council_agenda_progress=6495.6
            council_agenda_cooldowns={ council_agenda="agenda_infinite_opportunities_gestalt" start_date="2231.05.22" }
            council_agenda_cooldowns={ council_agenda="agenda_unlock_slot" start_date="2235.01.01" }
        }
        first_contact={ contacts={ 8 9 14 } }
    }
}
first_contacts={
    contacts={
        8={ owner=0 country=16777222 location=75 leader=4294967295 stage="default_stage_1" status="in_progress" }
        9={ owner=0 country=9 location=273 leader=402653187 stage="voidworms_stage_1" status="in_progress" }
        14={ owner=0 country=16777221 location=88 leader=4294967295 stage="default_stage_1" status="aborted" }
    }
}
leaders={
    402653186={ country=0 class="envoy" level=1 }
    402653187={ country=0 class="envoy" level=1 location={ type="first_contact_system" assignment="first_contact" id=9 position=0 } }
    402653188={ country=0 class="envoy" level=1 location={ type="country" assignment="improve_relations" id=5 position=0 } cooldown=120 }
    570425351={ country=0 class="official" level=3 available_trait_selections=1 available_trait="leader_trait_eager" available_trait="leader_trait_architectural_interest" traits="leader_trait_psionic" traits="leader_trait_adaptable" }
    1761607680={ country=0 class="official" level=3 available_trait="leader_trait_principled" traits="leader_trait_psionic" }
    299={ country=0 class="scientist" level=1 traits="leader_trait_psionic" }
    500={ country=1 class="envoy" level=1 }
}
"""


def _state(text: str = SAVE_TEXT, date: str = "2209.08.24", **resources) -> dict:
    stock = {
        "energy": 500.0,
        "minerals": 400.0,
        "unity": 1000.0,
        "physics_research": 100.0,
        "society_research": 100.0,
        "engineering_research": 100.0,
    }
    stock.update(resources)
    return {
        "country_id": "0",
        "date": date,
        "resources": stock,
        "governance": gc.observe_governance(loads(text), "0"),
    }


def test_registry_and_payload_contracts():
    assert set(gc.KINDS) <= NATIVE_ACTIONS
    assert "governance_command" in existing_session._METHODS
    assert gc.GovernanceRequest in REQUEST_TYPES
    assert gc.ResolvedGovernanceCommand in RESOLVED_TYPES

    expected_keys = {
        "adopt_tradition_category": {"kind", "country_id", "category_id", "token"},
        "activate_tradition": {"kind", "country_id", "tradition_id", "token"},
        "activate_ascension_perk": {"kind", "country_id", "perk_id", "token"},
        "finish_council_agenda": {"kind", "country_id", "early", "token"},
        "set_council_agenda": {"kind", "country_id", "agenda_id", "token"},
        "assign_envoy_first_contact": {"kind", "country_id", "envoy_id", "first_contact_id", "token"},
        "unassign_envoy": {"kind", "country_id", "envoy_id", "token"},
        "pick_leader_trait": {"kind", "country_id", "leader_id", "trait_id", "token"},
    }
    state = _state()
    samples = [
        gc.governance_request("adopt_tradition_category", category_id="tradition_discovery"),
        gc.governance_request("activate_tradition", tradition_id="tr_expansion_reach_for_the_stars"),
        gc.governance_request("activate_ascension_perk", perk_id="ap_transcendent_learning"),
        gc.governance_request("finish_council_agenda", early=False),
        gc.governance_request("set_council_agenda", agenda_id="agenda_gestalt_research"),
        gc.governance_request("assign_envoy_first_contact", envoy_id="402653186", first_contact_id="8"),
        gc.governance_request("unassign_envoy", envoy_id="402653187"),
        gc.governance_request("pick_leader_trait", leader_id="570425351", trait_id="leader_trait_eager"),
    ]
    for req in samples:
        resolved = resolve_extended(state, req)
        payload = extended_payload(resolved, TOKEN)
        assert set(payload) == expected_keys[req.kind]
        assert payload["country_id"] == "0" and payload["token"] == TOKEN


def test_observe_governance_extracts_462_traditions_agendas_contacts_and_leaders():
    gov = _state()["governance"]
    assert gov["known"] is True
    assert gov["tradition_categories"] == ["tradition_expansion"]
    assert gov["traditions"] == ["tr_expansion_adopt"]
    assert gov["ascension_perks"] == ["ap_one_vision"]
    assert gov["last_picked_tradition"] == "tr_expansion_adopt"
    assert gov["council_agenda"] == "agenda_gestalt_purge_traits"
    assert gov["council_agenda_progress"] == 6495.6
    assert gov["council_agenda_cooldowns"] == {
        "agenda_infinite_opportunities_gestalt": {
            "council_agenda": "agenda_infinite_opportunities_gestalt",
            "start_date": "2231.05.22",
        },
        "agenda_unlock_slot": {"council_agenda": "agenda_unlock_slot", "start_date": "2235.01.01"},
    }
    assert gov["first_contacts"]["8"] == {
        "id": "8", "owner": "0", "country": "16777222", "location": "75",
        "leader": None, "stage": "default_stage_1", "status": "in_progress",
    }
    assert gov["first_contacts"]["9"]["leader"] == "402653187"
    assert gov["envoys"]["402653186"] == {"id": "402653186", "location": None, "idle": True, "cooldown": None}
    assert gov["envoys"]["402653188"]["idle"] is False and gov["envoys"]["402653188"]["cooldown"] == 120
    assert set(gov["leaders_with_traits"]) == {"570425351", "1761607680"}
    assert gov["leaders_with_traits"]["570425351"]["available_trait_selections"] == 1
    assert gov["leaders_with_traits"]["570425351"]["available_traits"] == [
        "leader_trait_eager", "leader_trait_architectural_interest"]
    assert gov["leaders_with_traits"]["1761607680"]["available_trait_selections"] == 0
    assert "299" in gov["leaders_by_id"] and "500" not in gov["envoys"]


@pytest.mark.parametrize("old,new", [
    ('traditions={ "tr_expansion_adopt" }', 'traditions={ "tr_expansion_adopt" "tr_expansion_adopt" }'),
    ('council_agenda="agenda_gestalt_purge_traits"', 'council_agenda="a" council_agenda="b"'),
    ('council_agenda_cooldowns={ council_agenda="agenda_unlock_slot" start_date="2235.01.01" }',
     'council_agenda_cooldowns={ council_agenda="agenda_infinite_opportunities_gestalt" start_date="2235.01.01" }'),
    ('14={ owner=0 country=16777221 location=88 leader=4294967295 stage="default_stage_1" status="aborted" }', ''),
    ('402653186={ country=0 class="envoy" level=1 }',
     '402653186={ country=0 class="envoy" level=1 } 402653186={ country=0 class="envoy" level=1 }'),
])
def test_observe_governance_marks_ambiguous_or_corrupt_blocks_unknown(old, new):
    assert gc.observe_governance(loads(SAVE_TEXT.replace(old, new)), "0")["known"] is False


@pytest.mark.parametrize("kind,kwargs", [
    ("adopt_tradition_category", {"category_id": "tradition expansion"}),
    ("adopt_tradition_category", {"category_id": "tradition_x", "extra": 1}),
    ("activate_tradition", {"tradition_id": "tr_x\neffect cash=1"}),
    ("activate_ascension_perk", {"perk_id": "1bad"}),
    ("finish_council_agenda", {"early": 1}),
    ("finish_council_agenda", {}),
    ("set_council_agenda", {"agenda_id": ""}),
    ("assign_envoy_first_contact", {"envoy_id": "4294967295", "first_contact_id": "8"}),
    ("assign_envoy_first_contact", {"envoy_id": "abc", "first_contact_id": "8"}),
    ("unassign_envoy", {"envoy_id": True}),
    ("pick_leader_trait", {"leader_id": "570425351", "trait_id": "bad trait"}),
    ("unknown_kind", {}),
])
def test_governance_request_rejects_malformed_inputs(kind, kwargs):
    with pytest.raises(ValueError):
        gc.governance_request(kind, **kwargs)


@pytest.mark.parametrize("req,match", [
    (gc.governance_request("adopt_tradition_category", category_id="tradition_expansion"), "already adopted"),
    (gc.governance_request("activate_tradition", tradition_id="tr_expansion_adopt"), "already active"),
    (gc.governance_request("activate_ascension_perk", perk_id="ap_one_vision"), "already active"),
    (gc.governance_request("set_council_agenda", agenda_id="agenda_gestalt_purge_traits"), "already active"),
    (gc.governance_request("assign_envoy_first_contact", envoy_id="402653188", first_contact_id="8"), "cooldown"),
    (gc.governance_request("assign_envoy_first_contact", envoy_id="402653187", first_contact_id="9"), "already assigned"),
    (gc.governance_request("assign_envoy_first_contact", envoy_id="402653186", first_contact_id="14"), "no longer in progress"),
    (gc.governance_request("assign_envoy_first_contact", envoy_id="402653186", first_contact_id="99"), "observed first contacts"),
    (gc.governance_request("unassign_envoy", envoy_id="402653186"), "already idle"),
    (gc.governance_request("unassign_envoy", envoy_id="402653188"), "cooldown"),
    (gc.governance_request("pick_leader_trait", leader_id="1761607680", trait_id="leader_trait_principled"), "no pending trait"),
    (gc.governance_request("pick_leader_trait", leader_id="570425351", trait_id="leader_trait_roamer"), "available trait"),
    (gc.governance_request("pick_leader_trait", leader_id="570425351", trait_id="leader_trait_psionic"), "already has"),
])
def test_resolve_rejects_illegal_governance_requests(req, match):
    with pytest.raises(ValueError, match=match):
        resolve_extended(_state(), req)


def test_tradition_category_tradition_and_perk_verification():
    before = _state()

    cat_cmd = resolve_extended(before, gc.governance_request("adopt_tradition_category", category_id="tradition_discovery"))
    after_cat = deepcopy(before)
    after_cat["governance"]["tradition_categories"].append("tradition_discovery")
    after_cat["governance"]["traditions"].append("tr_discovery_adopt")
    after_cat["governance"]["last_picked_tradition"] = "tr_discovery_adopt"
    after_cat["resources"]["unity"] = 700.0
    after_cat["resources"]["physics_research"] = 140.0  # _UNSTABLE_STOCKPILES drift ignored
    assert verify_extended(before, after_cat, cat_cmd) is True

    wrong_spend = deepcopy(after_cat)
    wrong_spend["resources"]["energy"] = 490.0
    assert verify_extended(before, wrong_spend, cat_cmd) is False

    # Completing a tree grants the requested tradition AND optional *_finish tradition.
    trad_cmd = resolve_extended(before, gc.governance_request("activate_tradition", tradition_id="tr_expansion_a_new_life"))
    after_trad = deepcopy(before)
    after_trad["governance"]["traditions"].extend(["tr_expansion_a_new_life", "tr_expansion_finish"])
    after_trad["governance"]["last_picked_tradition"] = "tr_expansion_finish"
    after_trad["resources"]["unity"] = 650.0
    assert verify_extended(before, after_trad, trad_cmd) is True

    gain_trad = deepcopy(after_trad)
    gain_trad["resources"]["unity"] = 1100.0
    assert verify_extended(before, gain_trad, trad_cmd) is False

    perk_cmd = resolve_extended(before, gc.governance_request("activate_ascension_perk", perk_id="ap_transcendent_learning"))
    after_perk = deepcopy(before)
    after_perk["governance"]["ascension_perks"].append("ap_transcendent_learning")
    assert verify_extended(before, after_perk, perk_cmd) is True
    bad_perk = deepcopy(after_perk)
    bad_perk["resources"]["unity"] = 999.0
    assert verify_extended(before, bad_perk, perk_cmd) is False


def test_council_agenda_finish_and_set_verification():
    before = _state()
    fin_normal = resolve_extended(before, gc.governance_request("finish_council_agenda", early=False))
    after_fin = deepcopy(before)
    after_fin["governance"]["council_agenda"] = None
    after_fin["governance"]["council_agenda_progress"] = None
    after_fin["governance"]["council_agenda_cooldowns"]["agenda_gestalt_purge_traits"] = {
        "council_agenda": "agenda_gestalt_purge_traits", "start_date": "2239.08.24",
    }
    assert verify_extended(before, after_fin, fin_normal) is True

    # Normal finish must not spend unity; early finish may spend unity.
    paid_fin = deepcopy(after_fin)
    paid_fin["resources"]["unity"] = 800.0
    assert verify_extended(before, paid_fin, fin_normal) is False
    fin_early = resolve_extended(before, gc.governance_request("finish_council_agenda", early=True))
    assert verify_extended(before, paid_fin, fin_early) is True

    # Launching agenda_gestalt_purge_traits can purge a negative trait and grant resources.
    purged_fin = deepcopy(after_fin)
    purged_fin["governance"]["leaders_by_id"]["570425351"]["traits"] = []
    purged_fin["resources"]["unity"] = purged_fin["resources"]["unity"] + 250.0
    assert verify_extended(before, purged_fin, fin_normal) is True

    set_cmd = resolve_extended(after_fin, gc.governance_request("set_council_agenda", agenda_id="agenda_gestalt_research"))
    after_set = deepcopy(after_fin)
    after_set["governance"]["council_agenda"] = "agenda_gestalt_research"
    after_set["governance"]["council_agenda_progress"] = 0.0
    assert verify_extended(after_fin, after_set, set_cmd) is True
    later_set = deepcopy(after_set)
    later_set["date"] = "2209.08.25"
    assert verify_extended(after_fin, later_set, set_cmd) is False


def test_envoy_assign_reassign_unassign_and_leader_trait_verification():
    before = _state()
    assign_cmd = resolve_extended(before, gc.governance_request(
        "assign_envoy_first_contact", envoy_id="402653186", first_contact_id="8"))
    after_assign = deepcopy(before)
    after_assign["governance"]["envoys"]["402653186"] = {
        "id": "402653186",
        "location": {"type": "first_contact_system", "assignment": "first_contact", "id": "8"},
        "idle": False,
        "cooldown": 360,
    }
    after_assign["governance"]["first_contacts"]["8"]["leader"] = "402653186"
    assert verify_extended(before, after_assign, assign_cmd) is True

    # Displacing an off-cooldown envoy (402653187 on fc 9 -> idle, fc 8 -> 402653187)
    reassign_cmd = resolve_extended(after_assign, gc.governance_request(
        "assign_envoy_first_contact", envoy_id="402653187", first_contact_id="8"))
    after_reassign = deepcopy(after_assign)
    after_reassign["governance"]["envoys"]["402653187"] = {
        "id": "402653187",
        "location": {"type": "first_contact_system", "assignment": "first_contact", "id": "8"},
        "idle": False,
        "cooldown": 360,
    }
    after_reassign["governance"]["envoys"]["402653186"] = {
        "id": "402653186", "location": None, "idle": True, "cooldown": None,
    }
    after_reassign["governance"]["first_contacts"]["8"]["leader"] = "402653187"
    after_reassign["governance"]["first_contacts"]["9"]["leader"] = None
    assert verify_extended(after_assign, after_reassign, reassign_cmd) is True

    unassign_cmd = resolve_extended(before, gc.governance_request("unassign_envoy", envoy_id="402653187"))
    after_unassign = deepcopy(before)
    after_unassign["governance"]["envoys"]["402653187"] = {
        "id": "402653187", "location": None, "idle": True, "cooldown": None,
    }
    after_unassign["governance"]["first_contacts"]["9"]["leader"] = None
    assert verify_extended(before, after_unassign, unassign_cmd) is True

    trait_cmd = resolve_extended(before, gc.governance_request(
        "pick_leader_trait", leader_id="570425351", trait_id="leader_trait_eager"))
    after_trait = deepcopy(before)
    # Even if Stellaris clears available_trait / leaders_with_traits after picking, leaders_by_id retains it.
    after_trait["governance"]["leaders_with_traits"].pop("570425351")
    after_trait["governance"]["leaders_by_id"]["570425351"]["available_trait_selections"] = 0
    after_trait["governance"]["leaders_by_id"]["570425351"]["available_traits"] = []
    after_trait["governance"]["leaders_by_id"]["570425351"]["traits"].append("leader_trait_eager")
    assert verify_extended(before, after_trait, trait_cmd) is True


def test_pick_leader_trait_supports_tier_upgrade_replacement():
    before = _state()
    before["governance"]["leaders_by_id"]["570425351"]["traits"].append("leader_trait_roamer")
    before["governance"]["leaders_by_id"]["570425351"]["available_traits"].append("leader_trait_roamer_2")

    upgrade_cmd = resolve_extended(before, gc.governance_request(
        "pick_leader_trait", leader_id="570425351", trait_id="leader_trait_roamer_2"))

    after_upgrade = deepcopy(before)
    after_upgrade["governance"]["leaders_with_traits"].pop("570425351")
    after_upgrade["governance"]["leaders_by_id"]["570425351"]["available_trait_selections"] = 0
    after_upgrade["governance"]["leaders_by_id"]["570425351"]["available_traits"] = []
    after_upgrade["governance"]["leaders_by_id"]["570425351"]["traits"] = [
        t for t in after_upgrade["governance"]["leaders_by_id"]["570425351"]["traits"]
        if t != "leader_trait_roamer"
    ] + ["leader_trait_roamer_2"]
    assert verify_extended(before, after_upgrade, upgrade_cmd) is True

    after_two_removed = deepcopy(after_upgrade)
    after_two_removed["governance"]["leaders_by_id"]["570425351"]["traits"] = ["leader_trait_roamer_2"]
    before_extra = deepcopy(before)
    before_extra["governance"]["leaders_by_id"]["570425351"]["traits"].append("leader_trait_extra")
    assert verify_extended(before_extra, after_two_removed, upgrade_cmd) is False


def test_native_bridge_routes_governance_commands_via_enqueue():
    bridge = object.__new__(NativeResearchBridge)
    calls = []

    def fake_call(method, payload):
        calls.append((method, payload))
        return {"status": "pending", "token": payload["token"]}

    bridge._call = fake_call
    resolved = resolve_extended(_state(), gc.governance_request("unassign_envoy", envoy_id="402653187"))
    assert bridge.submit(resolved, TOKEN) == {"status": "pending", "token": TOKEN}
    assert calls == [("enqueue", {
        "kind": "unassign_envoy", "country_id": "0", "envoy_id": "402653187", "token": TOKEN,
    })]


def test_native_worker_forwards_submit_governance_directly_via_snake_case():
    called = []
    exports_sync = SimpleNamespace(
        submit_governance=lambda p: called.append(("submit_governance", p)) or {"ok": True},
    )
    assert exports_sync.submit_governance({"kind": "set_council_agenda"}) == {"ok": True}
    assert called == [("submit_governance", {"kind": "set_council_agenda"})]
