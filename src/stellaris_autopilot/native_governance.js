/* Corona Borealis v4.6.2 (9281) governance commands (traditions, ascension perks,
 * council agendas, first-contact envoys, and leader trait pool selection).
 * Concatenated after the core/legacy modules for Corona Borealis v4.6.2 only.
 * All addresses are direct 4.6.2 RVAs audited by native_profile_462.py.
 */
'use strict';

const qsGovKinds = new Set([
    'adopt_tradition_category',
    'activate_tradition',
    'activate_ascension_perk',
    'finish_council_agenda',
    'set_council_agenda',
    'assign_envoy_first_contact',
    'unassign_envoy',
    'pick_leader_trait',
]);

const qsGovKeyPattern = /^[A-Za-z][A-Za-z0-9_]{0,120}$/;

const qsCreateActivateTradition = new NativeFunction(base.add(0x25b2f0), 'pointer', [], 'win64');
const qsValidateActivateTradition = new NativeFunction(base.add(0x796a20), 'uint8', ['pointer', 'pointer'], 'win64');
const qsCreateActivatePerk = new NativeFunction(base.add(0x25b340), 'pointer', [], 'win64');
const qsValidateActivatePerk = new NativeFunction(base.add(0x796c30), 'uint8', ['pointer', 'pointer'], 'win64');

const qsCreateFinishAgenda = new NativeFunction(base.add(0x7a1850), 'pointer', [], 'win64');
const qsValidateFinishAgenda = new NativeFunction(base.add(0x78cd70), 'uint8', ['pointer', 'pointer'], 'win64');
const qsCreateEarlyFinishAgenda = new NativeFunction(base.add(0x7a18a0), 'pointer', [], 'win64');
const qsValidateEarlyFinishAgenda = new NativeFunction(base.add(0x78d440), 'uint8', ['pointer', 'pointer'], 'win64');
const qsCouncilAgendaGetCost = new NativeFunction(
    base.add(0x4e6da0),
    'pointer',
    ['pointer', 'pointer', 'pointer', 'uint8'],
    'win64'
);
const qsCreateSetAgenda = new NativeFunction(base.add(0x7a1cd0), 'pointer', [], 'win64');
const qsValidateSetAgenda = new NativeFunction(base.add(0x790260), 'uint8', ['pointer', 'pointer'], 'win64');

const qsCreateAddTraitFromPool = new NativeFunction(base.add(0xd02dd0), 'pointer', [], 'win64');
const qsValidateAddTraitFromPool = new NativeFunction(base.add(0x1ed6ab0), 'uint8', ['pointer', 'pointer'], 'win64');
const qsLeaderTraitFind = new NativeFunction(base.add(0x558b20), 'pointer', ['pointer', 'pointer'], 'win64');

const qsActivateTraditionVtable = 0x25333d8;
const qsActivatePerkVtable = 0x2533490;
const qsFinishAgendaVtable = 0x2587e18;
const qsEarlyFinishAgendaVtable = 0x2588320;
const qsSetAgendaVtable = 0x2587970;
const qsAddTraitFromPoolVtable = 0x25c1168;

function validGovToken(value) {
    return typeof value === 'string' && value.length > 0 && value.length <= 128 &&
        !/[\x00-\x1f]/.test(value);
}

function validGovKey(value) {
    return typeof value === 'string' && qsGovKeyPattern.test(value);
}

function canonicalGovernanceRequest(request) {
    if (request === null || typeof request !== 'object' || Array.isArray(request) ||
        !qsGovKinds.has(request.kind)) {
        return null;
    }
    const schemas = {
        adopt_tradition_category: 'category_id,country_id,kind,token',
        activate_tradition: 'country_id,kind,token,tradition_id',
        activate_ascension_perk: 'country_id,kind,perk_id,token',
        finish_council_agenda: 'country_id,early,kind,token',
        set_council_agenda: 'agenda_id,country_id,kind,token',
        assign_envoy_first_contact: 'country_id,envoy_id,first_contact_id,kind,token',
        unassign_envoy: 'country_id,envoy_id,kind,token',
        pick_leader_trait: 'country_id,kind,leader_id,token,trait_id',
    };
    const expectedKeys = schemas[request.kind];
    if (Object.keys(request).sort().join(',') !== expectedKeys ||
        request.country_id !== '0' || !validGovToken(request.token)) {
        throw new Error('Malformed typed governance request');
    }
    if (request.kind === 'adopt_tradition_category') {
        if (!validGovKey(request.category_id)) throw new Error('Malformed tradition category key');
        return {kind: request.kind, country_id: '0', category_id: request.category_id, token: request.token};
    }
    if (request.kind === 'activate_tradition') {
        if (!validGovKey(request.tradition_id)) throw new Error('Malformed tradition key');
        return {kind: request.kind, country_id: '0', tradition_id: request.tradition_id, token: request.token};
    }
    if (request.kind === 'activate_ascension_perk') {
        if (!validGovKey(request.perk_id)) throw new Error('Malformed ascension perk key');
        return {kind: request.kind, country_id: '0', perk_id: request.perk_id, token: request.token};
    }
    if (request.kind === 'finish_council_agenda') {
        if (typeof request.early !== 'boolean') throw new Error('Council agenda early flag must be boolean');
        return {kind: request.kind, country_id: '0', early: request.early, token: request.token};
    }
    if (request.kind === 'set_council_agenda') {
        if (!validGovKey(request.agenda_id)) throw new Error('Malformed council agenda key');
        return {kind: request.kind, country_id: '0', agenda_id: request.agenda_id, token: request.token};
    }
    if (request.kind === 'assign_envoy_first_contact') {
        if (!validId(request.envoy_id) || !validId(request.first_contact_id)) {
            throw new Error('Malformed first-contact envoy assignment handles');
        }
        return {kind: request.kind, country_id: '0', envoy_id: request.envoy_id,
            first_contact_id: request.first_contact_id, token: request.token};
    }
    if (request.kind === 'unassign_envoy') {
        if (!validId(request.envoy_id)) throw new Error('Malformed envoy handle');
        return {kind: request.kind, country_id: '0', envoy_id: request.envoy_id, token: request.token};
    }
    if (!validId(request.leader_id) || !validGovKey(request.trait_id)) {
        throw new Error('Malformed leader trait selection parameters');
    }
    return {kind: request.kind, country_id: '0', leader_id: request.leader_id,
        trait_id: request.trait_id, token: request.token};
}

function qsAssertGovCommandLayout(command, vtableRva, dtorRva, validateRva, executeRva, label) {
    if (command.isNull()) throw new Error(label + ' allocation failed');
    const vtable = command.readPointer();
    // An unrecognized command is never destroyed through a guessed vtable.
    if (!vtable.equals(base.add(vtableRva)) ||
        !vtable.readPointer().equals(base.add(dtorRva)) ||
        !vtable.add(0x40).readPointer().equals(base.add(validateRva)) ||
        !vtable.add(0x48).readPointer().equals(base.add(executeRva))) {
        throw new Error(label + ' layout mismatch');
    }
}

function qsGovTraditionEntry(databaseRva, key, limit, label) {
    const value = qsDatabaseObject(databaseRva, key, limit, label);
    if (value === null || value.add(0x71).readU8() !== 0) {
        throw new NativePreconditionError('The ' + label + ' entry is unavailable in the game database');
    }
    return value;
}

function qsBuildTraditionOrPerkCommand(targetPtr, perk, meta) {
    const command = perk ? qsCreateActivatePerk() : qsCreateActivateTradition();
    const vtableRva = perk ? qsActivatePerkVtable : qsActivateTraditionVtable;
    const validateRva = perk ? 0x796c30 : 0x796a20;
    const executeRva = perk ? 0x796ca0 : 0x796a90;
    const label = perk ? 'Ascension perk command' : 'Tradition command';
    qsAssertGovCommandLayout(command, vtableRva, 0x1caf90, validateRva, executeRva, label);
    if (command.add(0x20).readU32() !== 0xffffffff) {
        try { destroyUnsubmitted(command); } catch (_) { /* no second cleanup attempt */ }
        throw new Error(label + ' defaults mismatch');
    }
    command.add(0x20).writeU32(0);
    command.add(0x28).writePointer(targetPtr);
    const validateFn = perk ? qsValidateActivatePerk : qsValidateActivateTradition;
    return {command, validation: qsValidateWithReason(validateFn, command), meta};
}

function qsAdoptTraditionCategoryCommand(request) {
    const category = qsGovTraditionEntry(0x33573e8, request.category_id, 4096, 'tradition category');
    const adoptTradition = category.add(0x190).readPointer();
    if (adoptTradition.isNull() || adoptTradition.add(0x71).readU8() !== 0) {
        throw new NativePreconditionError('The tradition category has no valid adopt_tradition');
    }
    return qsBuildTraditionOrPerkCommand(adoptTradition, false, {
        native_tradition_category: request.category_id,
    });
}

function qsActivateTraditionCommand(request) {
    const trad = qsGovTraditionEntry(0x3357710, request.tradition_id, 8192, 'tradition');
    if (trad.add(0x80).readU32() === 2) {
        throw new NativePreconditionError('The selected tradition entry is an ascension perk');
    }
    return qsBuildTraditionOrPerkCommand(trad, false, {native_tradition: request.tradition_id});
}

function qsActivatePerkCommand(request) {
    const perk = qsGovTraditionEntry(0x3357708, request.perk_id, 4096, 'ascension perk');
    if (perk.add(0x80).readU32() !== 2) {
        throw new NativePreconditionError('The selected ascension perk entry does not have perk kind');
    }
    return qsBuildTraditionOrPerkCommand(perk, true, {native_ascension_perk: request.perk_id});
}

function qsFinishAgendaCommand(request) {
    const country = qsPlayerCountry();
    if (country === null) throw new NativePreconditionError('The player country 0 is unavailable');
    const gov = country.add(0x1db0).readPointer();
    if (gov.isNull()) throw new NativePreconditionError('Country government is unavailable');
    const agenda = gov.add(0x60).readPointer();
    const nullAgenda = base.add(0x3358230).readPointer();
    if (agenda.isNull() || (!nullAgenda.isNull() && agenda.equals(nullAgenda)) ||
        agenda.add(0x71).readU8() !== 0) {
        throw new NativePreconditionError('No active council agenda is currently selected');
    }
    if (!request.early) {
        const outCost = Memory.alloc(8);
        outCost.writeS64(0);
        const costPtr = qsCouncilAgendaGetCost(agenda, outCost, country, 0);
        const cost = costPtr.readS64();
        const progress = gov.add(0x68).readS64();
        if (progress.compare(cost) < 0) {
            throw new NativePreconditionError('Council agenda progress has not reached completion cost');
        }
        const command = qsCreateFinishAgenda();
        qsAssertGovCommandLayout(command, qsFinishAgendaVtable, 0x1cafd0, 0x78cd70, 0x78c840,
            'Finish council agenda command');
        if (command.add(0x20).readU32() !== 0xffffffff) {
            try { destroyUnsubmitted(command); } catch (_) { /* no second cleanup attempt */ }
            throw new Error('Finish council agenda command defaults mismatch');
        }
        command.add(0x20).writeU32(0);
        return {command, validation: qsValidateWithReason(qsValidateFinishAgenda, command),
            meta: {early: false}};
    }
    const command = qsCreateEarlyFinishAgenda();
    qsAssertGovCommandLayout(command, qsEarlyFinishAgendaVtable, 0x1cafd0, 0x78d440, 0x78ce00,
        'Early finish council agenda command');
    if (command.add(0x20).readU32() !== 0xffffffff) {
        try { destroyUnsubmitted(command); } catch (_) { /* no second cleanup attempt */ }
        throw new Error('Early finish council agenda command defaults mismatch');
    }
    command.add(0x20).writeU32(0);
    return {command, validation: qsValidateWithReason(qsValidateEarlyFinishAgenda, command),
        meta: {early: true}};
}

function qsSetAgendaCommand(request) {
    const command = qsCreateSetAgenda();
    qsAssertGovCommandLayout(command, qsSetAgendaVtable, 0x690db0, 0x790260, 0x790150,
        'Set council agenda command');
    if (command.add(0x50).readU32() !== 0xffffffff) {
        try { destroyUnsubmitted(command); } catch (_) { /* no second cleanup attempt */ }
        throw new Error('Set council agenda command defaults mismatch');
    }
    try {
        assignString(command.add(0x20), Memory.allocUtf8String(request.agenda_id), request.agenda_id.length);
        if (keyAt(command.add(0x20), 0x10, 0x20, 0x28) !== request.agenda_id) {
            throw new Error('Council agenda name assignment mismatch');
        }
        command.add(0x50).writeU32(0);
    } catch (error) {
        try { destroyUnsubmitted(command); } catch (_) { /* no second cleanup attempt */ }
        throw error;
    }
    return {command, validation: qsValidateWithReason(qsValidateSetAgenda, command),
        meta: {native_council_agenda: request.agenda_id}};
}

function qsFirstContactObject(id) {
    const pool = base.add(0x335a108).readPointer();
    if (pool.isNull()) throw new NativePreconditionError('The first-contact pool is unavailable');
    const entries = pool.add(0x18).readPointer();
    const count = pool.add(0x20).readU32();
    if (entries.isNull() || count < 1 || count > 0x100000) {
        throw new NativePreconditionError('Unrecognized first-contact pool layout');
    }
    const index = id % 0x1000000;
    if (index >= count) throw new NativePreconditionError('The first contact is not in the pool');
    const fc = entries.add(index * 0x10 + 8).readPointer();
    if (fc.isNull()) throw new NativePreconditionError('The first contact no longer exists');
    if (fc.add(0x08).readU32() !== id) {
        throw new NativePreconditionError('The first-contact handle does not match its id');
    }
    return fc;
}

function qsAssignEnvoyFirstContactCommand(request) {
    const envoyId = Number(request.envoy_id);
    const fcId = Number(request.first_contact_id);
    qsLeaderObject(envoyId);
    const fc = qsFirstContactObject(fcId);
    if (fc.add(0x2c).readU32() !== 0) {
        throw new NativePreconditionError('The first contact does not belong to country 0');
    }
    const status = fc.add(0x320).readU8();
    if (status === 2 || status === 3) {
        throw new NativePreconditionError('The first contact is already completed or closed');
    }
    const command = qsCreateAssignLeader();
    qsAssertGovCommandLayout(command, qsAssignLeaderVtable, 0x781640, 0x1ed5a60, 0x1ed59f0,
        'Envoy command');
    if (command.add(0x20).readU32() !== 0xffffffff || command.add(0x24).readU8() !== 0 ||
        command.add(0x28).readU32() !== 10 || command.add(0x2c).readU32() !== 0xffffffff ||
        command.add(0x30).readS32() !== 0 || command.add(0x34).readU8() !== 1) {
        try { destroyUnsubmitted(command); } catch (_) { /* no second cleanup attempt */ }
        throw new Error('Envoy command defaults mismatch');
    }
    command.add(0x20).writeU32(envoyId);
    command.add(0x24).writeU8(8);
    command.add(0x28).writeU32(5);
    command.add(0x2c).writeU32(fcId);
    command.add(0x30).writeS32(0);
    command.add(0x34).writeU8(1);
    return {command, validation: qsValidateWithReason(qsValidateAssignLeader, command),
        meta: {native_envoy_handle: envoyId, native_first_contact_handle: fcId}};
}

function qsUnassignEnvoyCommand(request) {
    const envoyId = Number(request.envoy_id);
    qsLeaderObject(envoyId);
    const command = qsCreateAssignLeader();
    qsAssertGovCommandLayout(command, qsAssignLeaderVtable, 0x781640, 0x1ed5a60, 0x1ed59f0,
        'Envoy command');
    if (command.add(0x20).readU32() !== 0xffffffff || command.add(0x24).readU8() !== 0 ||
        command.add(0x28).readU32() !== 10 || command.add(0x2c).readU32() !== 0xffffffff ||
        command.add(0x30).readS32() !== 0 || command.add(0x34).readU8() !== 1) {
        try { destroyUnsubmitted(command); } catch (_) { /* no second cleanup attempt */ }
        throw new Error('Envoy command defaults mismatch');
    }
    command.add(0x20).writeU32(envoyId);
    command.add(0x24).writeU8(0);
    command.add(0x28).writeU32(0xa);
    command.add(0x2c).writeU32(0xffffffff);
    command.add(0x30).writeS32(0);
    command.add(0x34).writeU8(1);
    return {command, validation: qsValidateWithReason(qsValidateAssignLeader, command),
        meta: {native_envoy_handle: envoyId}};
}

function qsLeaderPoolHasTrait(leader, arrayOffset, countOffset, traitPtr) {
    const count = leader.add(countOffset).readS32();
    const entries = leader.add(arrayOffset).readPointer();
    if (count < 0 || count > 256 || (count > 0 && entries.isNull())) {
        throw new Error('Unrecognized leader candidate trait pool layout');
    }
    for (let index = 0; index < count; index++) {
        if (entries.add(index * 8).readPointer().equals(traitPtr)) return true;
    }
    return false;
}

function qsPickLeaderTraitCommand(request) {
    const leaderId = Number(request.leader_id);
    const leader = qsLeaderObject(leaderId);
    if (leader.add(0x74c).readS32() <= 0) {
        throw new NativePreconditionError('Leader has no pending trait selection');
    }
    const traitDb = base.add(0x33579e8).readPointer();
    if (traitDb.isNull()) throw new NativePreconditionError('The leader trait database is unavailable');
    const traitName = Memory.alloc(0x30);
    traitName.writeByteArray(new Array(0x30).fill(0));
    traitName.add(0x28).writeU64(15);
    assignString(traitName, Memory.allocUtf8String(request.trait_id), request.trait_id.length);
    let traitPtr;
    try {
        traitPtr = qsLeaderTraitFind(traitDb, traitName);
    } finally {
        cleanString(traitName);
    }
    if (traitPtr.isNull()) {
        throw new NativePreconditionError('The leader trait is not in the game database');
    }
    if (!qsLeaderPoolHasTrait(leader, 0x758, 0x764, traitPtr) &&
        !qsLeaderPoolHasTrait(leader, 0x770, 0x77c, traitPtr)) {
        throw new NativePreconditionError('The leader trait is not in the leader candidate pools');
    }
    const command = qsCreateAddTraitFromPool();
    qsAssertGovCommandLayout(command, qsAddTraitFromPoolVtable, 0x792500, 0x1ed6ab0, 0x1ed65d0,
        'Pick leader trait command');
    if (command.add(0x20).readU32() !== 0xffffffff || command.add(0x24).readU32() !== 0xffffffff ||
        command.add(0x50).readU64().toNumber() !== 15) {
        try { destroyUnsubmitted(command); } catch (_) { /* no second cleanup attempt */ }
        throw new Error('Pick leader trait command defaults mismatch');
    }
    try {
        command.add(0x20).writeU32(leaderId);
        command.add(0x24).writeU32(0);
        assignString(command.add(0x28), Memory.allocUtf8String(request.trait_id), request.trait_id.length);
        if (keyAt(command.add(0x28), 0x10, 0x20, 0x28) !== request.trait_id) {
            throw new Error('Leader trait name assignment mismatch');
        }
    } catch (error) {
        try { destroyUnsubmitted(command); } catch (_) { /* no second cleanup attempt */ }
        throw error;
    }
    return {command, validation: qsValidateWithReason(qsValidateAddTraitFromPool, command),
        meta: {native_leader_handle: leaderId, native_trait: request.trait_id}};
}

function prepareGovernanceCommand(input) {
    const request = canonicalGovernanceRequest(input);
    if (request === null) throw new Error('Unknown governance command kind');
    if (request.kind === 'adopt_tradition_category') return qsAdoptTraditionCategoryCommand(request);
    if (request.kind === 'activate_tradition') return qsActivateTraditionCommand(request);
    if (request.kind === 'activate_ascension_perk') return qsActivatePerkCommand(request);
    if (request.kind === 'finish_council_agenda') return qsFinishAgendaCommand(request);
    if (request.kind === 'set_council_agenda') return qsSetAgendaCommand(request);
    if (request.kind === 'assign_envoy_first_contact') return qsAssignEnvoyFirstContactCommand(request);
    if (request.kind === 'unassign_envoy') return qsUnassignEnvoyCommand(request);
    return qsPickLeaderTraitCommand(request);
}

function submitGovernance(payload) {
    const canonical = canonicalGovernanceRequest(payload);
    if (canonical === null) throw new Error('Unknown governance command kind');
    if (states.has(canonical.token)) {
        if (JSON.stringify(requests.get(canonical.token)) !== JSON.stringify(canonical)) {
            throw new Error('Operation token is bound to a different request');
        }
        return stateFor(canonical.token);
    }
    if (pauseState().paused !== true) {
        requests.set(canonical.token, canonical);
        states.set(canonical.token, {status: 'blocked', consumed: true, submitted: false,
            reason: 'The live game must still be paused before this command'});
        return stateFor(canonical.token);
    }
    let command = null;
    let transferred = false;
    try {
        const prepared = prepareGovernanceCommand(canonical);
        command = prepared.command;
        if (command === null || command.isNull()) {
            throw new Error('Governance command adapter returned no command');
        }
        const validation = prepared.validation || {
            allowed: prepared.validate(command, ptr(0)) !== 0,
            reason: 'Normal native governance command validation rejected',
        };
        if (!validation.allowed) {
            const rejected = command;
            command = null;
            destroyUnsubmitted(rejected);
            requests.set(canonical.token, canonical);
            states.set(canonical.token, {status: 'blocked', reason: validation.reason,
                consumed: true, submitted: false});
            return stateFor(canonical.token);
        }
        transferred = true;
        dispatch(command, 0);
        command = null;
        requests.set(canonical.token, canonical);
        states.set(canonical.token, {status: 'submitted', consumed: true, submitted: true,
            ...(prepared.meta || {}), game_thread_id: Process.getCurrentThreadId()});
        return stateFor(canonical.token);
    } catch (error) {
        if (!transferred && command !== null && !command.isNull()) {
            const abandoned = command;
            command = null;
            try { destroyUnsubmitted(abandoned); } catch (_) { /* one cleanup attempt only */ }
        }
        if (error instanceof NativePreconditionError && !transferred) {
            requests.set(canonical.token, canonical);
            states.set(canonical.token, {status: 'blocked', consumed: true, submitted: false,
                reason: String(error)});
            return stateFor(canonical.token);
        }
        throw error;
    }
}

if (typeof rpc !== 'undefined' && rpc && rpc.exports) {
    rpc.exports.submitGovernance = submitGovernance;
}
