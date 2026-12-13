"""Offline static and Node VM tests for the Corona Borealis v4.6.2 (9281) native profile."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile

import pytest

from stellaris_autopilot import native_builds, native_profile_462 as np462

PACKAGE_DIR = Path(native_builds.__file__).parent
SCRIPTS_DIR = PACKAGE_DIR.parent.parent / "scripts"
TOKEN = "a" * 32
CORONA = native_builds.build_for_hash(native_builds.CORONA_BOREALIS_462_SHA256)
SKIP_NODE = pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is not installed")
GUARD_ERROR = "Loaded game code does not match the reviewed native profile"


NODE_VM_462_HARNESS = r"""
'use strict';
const vm = require('vm');
const job = JSON.parse(require('fs').readFileSync(0, 'utf8'));

class Arena {
  constructor() {
    this.slabs = [];
    this.nextAddr = 0x200000000n;
    this.regions = [];
    this.nextStatic = 0x140000000n;
  }
  alloc(size, addr = null) {
    const n = Math.max(1, Number(size));
    const buf = new ArrayBuffer(n);
    const u8 = new Uint8Array(buf);
    const dv = new DataView(buf);
    let base;
    if (addr === null) {
      base = this.nextAddr;
      this.nextAddr += BigInt(((n + 63) & ~63) + 64);
    } else {
      base = BigInt(addr);
    }
    const slab = { base, size: n, u8, dv };
    this.slabs.push(slab);
    return slab;
  }
  _resolve(addr, width = 1) {
    const a = BigInt(addr);
    for (let i = this.slabs.length - 1; i >= 0; i--) {
      const s = this.slabs[i];
      if (a >= s.base && a + BigInt(width) <= s.base + BigInt(s.size)) {
        return { slab: s, off: Number(a - s.base) };
      }
    }
    throw new Error('Unmapped memory access at 0x' + a.toString(16) + ' (len=' + width + ')');
  }
  readBytes(addr, len) {
    const { slab, off } = this._resolve(addr, len);
    return slab.u8.slice(off, off + len).buffer;
  }
  writeBytes(addr, arr) {
    const src = arr instanceof ArrayBuffer ? new Uint8Array(arr) : new Uint8Array(arr);
    const { slab, off } = this._resolve(addr, src.length);
    slab.u8.set(src, off);
  }
  writeAscii(addr, text) {
    const bytes = Buffer.from(text + '\0', 'utf8');
    this.writeBytes(addr, bytes);
  }
  readAscii(addr, len = null) {
    const a = BigInt(addr);
    for (let i = this.slabs.length - 1; i >= 0; i--) {
      const s = this.slabs[i];
      if (a >= s.base && a < s.base + BigInt(s.size)) {
        const start = Number(a - s.base);
        const maxLen = len === null ? s.size - start : Math.min(Number(len), s.size - start);
        let end = start;
        if (len === null) {
          while (end < start + maxLen && s.u8[end] !== 0) end++;
        } else {
          end = start + maxLen;
        }
        return Buffer.from(s.u8.slice(start, end)).toString('utf8');
      }
    }
    throw new Error('Unmapped string read at 0x' + a.toString(16));
  }
}

function makePtrClass(arena) {
  class Ptr {
    constructor(v) {
      if (v instanceof Ptr) this.addr = v.addr;
      else if (typeof v === 'bigint') this.addr = v;
      else if (typeof v === 'number') this.addr = BigInt(v);
      else if (typeof v === 'string') this.addr = BigInt(v);
      else throw new Error('Invalid pointer value');
    }
    isNull() { return this.addr === 0n; }
    equals(o) { return this.addr === new Ptr(o).addr; }
    add(n) { return new Ptr(this.addr + BigInt(n)); }
    sub(n) { return new Ptr(this.addr - BigInt(n)); }
    toString() { return '0x' + this.addr.toString(16); }
    toNumber() { return Number(this.addr); }
    readU8() { const r = arena._resolve(this.addr, 1); return r.slab.dv.getUint8(r.off); }
    writeU8(v) { const r = arena._resolve(this.addr, 1); r.slab.dv.setUint8(r.off, Number(v) & 0xff); }
    readS8() { const r = arena._resolve(this.addr, 1); return r.slab.dv.getInt8(r.off); }
    writeS8(v) { const r = arena._resolve(this.addr, 1); r.slab.dv.setInt8(r.off, Number(v)); }
    readU32() { const r = arena._resolve(this.addr, 4); return r.slab.dv.getUint32(r.off, true); }
    writeU32(v) { const r = arena._resolve(this.addr, 4); r.slab.dv.setUint32(r.off, Number(v) >>> 0, true); }
    readS32() { const r = arena._resolve(this.addr, 4); return r.slab.dv.getInt32(r.off, true); }
    writeS32(v) { const r = arena._resolve(this.addr, 4); r.slab.dv.setInt32(r.off, Number(v) | 0, true); }
    readU64() {
      const r = arena._resolve(this.addr, 8);
      const val = r.slab.dv.getBigUint64(r.off, true);
      return { valueOf: () => Number(val), toNumber: () => Number(val), toBigInt: () => val };
    }
    writeU64(v) { const r = arena._resolve(this.addr, 8); r.slab.dv.setBigUint64(r.off, BigInt(v), true); }
    readS64() {
      const r = arena._resolve(this.addr, 8);
      const val = r.slab.dv.getBigInt64(r.off, true);
      return {
        valueOf: () => Number(val),
        toNumber: () => Number(val),
        toBigInt: () => val,
        compare: (other) => {
          const ov = typeof other === 'object' && other !== null && typeof other.toBigInt === 'function'
            ? other.toBigInt() : BigInt(other);
          return val < ov ? -1 : val > ov ? 1 : 0;
        },
      };
    }
    writeS64(v) { const r = arena._resolve(this.addr, 8); r.slab.dv.setBigInt64(r.off, BigInt(v), true); }
    readPointer() { return new Ptr(this.readU64().toBigInt()); }
    writePointer(v) { this.writeU64(new Ptr(v).addr); }
    readByteArray(n) { return arena.readBytes(this.addr, Number(n)); }
    writeByteArray(arr) { arena.writeBytes(this.addr, arr); }
    readUtf8String(n = null) { return arena.readAscii(this.addr, n); }
    writeUtf8String(s) { arena.writeAscii(this.addr, s); }
    readUtf16String(n = null) { return arena.readAscii(this.addr, n); }
  }
  return Ptr;
}

function installSignatures(arena, baseAddr, signatures) {
  for (const [rva, hex] of signatures) {
    const buf = Buffer.from(hex, 'hex');
    const slab = arena.alloc(buf.length, baseAddr + BigInt(rva));
    slab.u8.set(buf, 0);
  }
}

function runGuardCheck(testCase) {
  const arena = new Arena();
  const Ptr = makePtrClass(arena);
  const baseAddr = 0x140000000n;
  installSignatures(arena, baseAddr, job.signatures);
  if (testCase.mutation) {
    const [rva, byteOff, newVal] = testCase.mutation;
    const { slab, off } = arena._resolve(baseAddr + BigInt(rva) + BigInt(byteOff), 1);
    slab.u8[off] = newVal;
  }
  const ops = [];
  let exportsObj = null;
  const rpc = {};
  Object.defineProperty(rpc, 'exports', {
    get() { return exportsObj; },
    set(v) { exportsObj = v; },
  });
  const sandbox = {
    Process: {
      id: 1234,
      getModuleByName(name) {
        ops.push('getModuleByName:' + name);
        const base = new Ptr(baseAddr);
        return { base, getExportByName: () => base, findExportByName: () => base };
      },
      getCurrentThreadId: () => 1,
    },
    NativeFunction: function () { ops.push('NativeFunction'); return () => new Ptr(0n); },
    NativeCallback: function () { ops.push('NativeCallback'); return new Ptr(0n); },
    Memory: {
      alloc: (n) => new Ptr(arena.alloc(n).base),
      allocUtf8String: (s) => { const sl = arena.alloc(Buffer.byteLength(s) + 1); arena.writeAscii(sl.base, s); return new Ptr(sl.base); },
    },
    Interceptor: { attach() { ops.push('Interceptor.attach'); return { detach() {} }; } },
    ptr: (x) => new Ptr(x),
    NULL: new Ptr(0n),
    send() {},
    console,
    rpc,
  };
  let err = null;
  try {
    new vm.Script(job.source, { filename: 'native_462.js' }).runInContext(vm.createContext(sandbox));
  } catch (e) {
    err = String(e && e.message);
  }
  return { name: testCase.name, error: err, ops, hasExports: exportsObj !== null };
}

function runFunctionalSuite() {
  const arena = new Arena();
  const Ptr = makePtrClass(arena);
  const baseAddr = 0x140000000n;
  installSignatures(arena, baseAddr, job.signatures);
  // Ensure global data region base+0x3300000..base+0x3400000 and vtable stubs live in mapped slabs
  arena.alloc(0x100000, baseAddr + 0x3300000n);
  const vtableRegion = arena.alloc(0x100000, baseAddr + 0x2500000n);
  arena.alloc(0x40000, baseAddr + 0x24e0000n);

  function writeKeyStruct(str) {
    const obj = arena.alloc(0x60);
    const p = new Ptr(obj.base);
    p.add(0x20).writeUtf8String(str);
    p.add(0x30).writeU64(str.length);
    p.add(0x38).writeU64(31);
    return p;
  }
  function makeNamedObj(offset, key) {
    const obj = arena.alloc(offset + 0x60);
    const p = new Ptr(obj.base);
    const textBuf = arena.alloc(key.length + 8);
    arena.writeAscii(textBuf.base, key);
    p.add(offset).writePointer(textBuf.base);
    p.add(offset + 0x10).writeU64(key.length);
    p.add(offset + 0x18).writeU64(Math.max(31, key.length + 1));
    return p;
  }
  function writeFlatDb(globalRva, keys, extraSize = 0x100) {
    const db = arena.alloc(0x80);
    const ptrArr = arena.alloc(Math.max(1, keys.length) * 8);
    const objs = keys.map((k, idx) => {
      const obj = arena.alloc(Math.max(0x2000, extraSize));
      const p = new Ptr(obj.base);
      const text = arena.alloc(k.length + 4);
      arena.writeAscii(text.base, k);
      p.add(0x20).writePointer(text.base);
      p.add(0x30).writeU64(k.length);
      p.add(0x38).writeU64(Math.max(31, k.length + 1));
      new Ptr(ptrArr.base).add(idx * 8).writePointer(p);
      return p;
    });
    new Ptr(db.base).add(0x58).writePointer(ptrArr.base);
    new Ptr(db.base).add(0x64).writeU32(keys.length);
    new Ptr(baseAddr + BigInt(globalRva)).writePointer(db.base);
    return objs;
  }
  function makePool(globalRva, maxEntries) {
    const pool = arena.alloc(0x40);
    const entries = arena.alloc(maxEntries * 16);
    new Ptr(pool.base).add(0x18).writePointer(entries.base);
    new Ptr(pool.base).add(0x20).writeU32(maxEntries);
    new Ptr(baseAddr + BigInt(globalRva)).writePointer(pool.base);
    return { pool: new Ptr(pool.base), entries: new Ptr(entries.base) };
  }

  // 1. GameSession (+0x594 paused, +0x1080 save_manager)
  const session = arena.alloc(0x1200);
  const saveMgr = arena.alloc(0x40);
  new Ptr(session.base).add(0x594).writeU8(1);
  new Ptr(session.base).add(0x595).writeU8(0);
  new Ptr(session.base).add(0x1080).writePointer(saveMgr.base);
  new Ptr(baseAddr + 0x335a3d8n).writePointer(session.base);

  // 2. Technology DB (+0x70 buckets, +0x7c mask, +0x80 tail)
  const techDb = arena.alloc(0xa0);
  const techBuckets = arena.alloc(2 * 0x40);
  const techObj = makeNamedObj(0x20, 'tech_lasers_1');
  const b0 = new Ptr(techBuckets.base);
  b0.add(4).writeU8(1);
  const tStr = arena.alloc(32);
  arena.writeAscii(tStr.base, 'tech_lasers_1');
  b0.add(0x18).writePointer(tStr.base);
  b0.add(0x28).writeU64('tech_lasers_1'.length);
  b0.add(0x30).writeU64(31);
  b0.add(0x38).writePointer(techObj);
  new Ptr(techDb.base).add(0x70).writePointer(techBuckets.base);
  new Ptr(techDb.base).add(0x7c).writeU32(1);
  new Ptr(techDb.base).add(0x80).writeU8(0);
  new Ptr(baseAddr + 0x3357800n).writePointer(techDb.base);

  // 3. CEventManager (+0x330 subobject)
  const evtMgr = arena.alloc(0x400);
  new Ptr(baseAddr + 0x3357af8n).writePointer(evtMgr.base);

  // 4. Colony / Planet / Queue / District / ZoneSlot / Zone / Building
  const colonyId = 10, planetId = 20, queueId = 30, districtId = 40;
  const emptySlotHandle = 50, occupiedSlotHandle = 51, zoneId = 60, buildingId = 70;
  const colonyPool = makePool(0x335a388, 128);
  const planetPool = makePool(0x335a360, 128);
  const queuePool = makePool(0x335a118, 128);
  const districtPool = makePool(0x335a278, 128);
  const slotPool = makePool(0x335a128, 128);
  const zonePool = makePool(0x335a350, 128);
  const buildingPool = makePool(0x335a270, 128);

  const ownerVtable = arena.alloc(0x80);
  const getOwnerRva = 0x2001000;
  new Ptr(ownerVtable.base).add(0x58).writePointer(baseAddr + BigInt(getOwnerRva));
  const ownerObj = arena.alloc(0x100);
  new Ptr(ownerObj.base).writePointer(ownerVtable.base);
  new Ptr(ownerObj.base).add(0xc4).writeU32(queueId);

  const colonyObj = arena.alloc(0x1200);
  new Ptr(colonyObj.base).add(0x10).writeU32(colonyId);
  new Ptr(colonyObj.base).add(0x10fc).writeS8(0);
  new Ptr(colonyObj.base).add(0x10f8).writeU32(planetId);
  const distVec = arena.alloc(16);
  new Ptr(distVec.base).writeU32(districtId);
  new Ptr(colonyObj.base).add(0x88).writePointer(distVec.base);
  new Ptr(colonyObj.base).add(0x94).writeS32(1);
  colonyPool.entries.add(colonyId * 16 + 8).writePointer(colonyObj.base);

  const planetObj = arena.alloc(0x40);
  new Ptr(planetObj.base).add(0x18).writeU32(planetId);
  planetPool.entries.add(planetId * 16 + 8).writePointer(planetObj.base);

  const queueObj = arena.alloc(0x40);
  new Ptr(queueObj.base).add(8).writeU32(queueId);
  queuePool.entries.add(queueId * 16 + 8).writePointer(queueObj.base);

  const districtObj = arena.alloc(0x60);
  new Ptr(districtObj.base).add(8).writeU32(districtId);
  const slotVec = arena.alloc(16);
  new Ptr(slotVec.base).add(0).writeU32(emptySlotHandle);
  new Ptr(slotVec.base).add(4).writeU32(occupiedSlotHandle);
  new Ptr(districtObj.base).add(0x30).writePointer(slotVec.base);
  new Ptr(districtObj.base).add(0x3c).writeS32(2);
  districtPool.entries.add(districtId * 16 + 8).writePointer(districtObj.base);

  const emptySlot = arena.alloc(0x40);
  new Ptr(emptySlot.base).add(0x10).writeU32(emptySlotHandle);
  new Ptr(emptySlot.base).add(0x20).writeU32(0xffffffff);
  slotPool.entries.add(emptySlotHandle * 16 + 8).writePointer(emptySlot.base);

  const occSlot = arena.alloc(0x40);
  new Ptr(occSlot.base).add(0x10).writeU32(occupiedSlotHandle);
  new Ptr(occSlot.base).add(0x20).writeU32(zoneId);
  slotPool.entries.add(occupiedSlotHandle * 16 + 8).writePointer(occSlot.base);

  const zoneTypes = writeFlatDb(0x3357ac0, ['zone_city', 'zone_research']);
  const bldgTypes = writeFlatDb(0x3357a48, ['building_lab_1', 'building_lab_2']);
  bldgTypes[0].add(0x1a68).writeS32(0);
  bldgTypes[1].add(0x1a68).writeS32(0);

  const zoneObj = arena.alloc(0x200);
  new Ptr(zoneObj.base).add(8).writeU32(zoneId);
  new Ptr(zoneObj.base).add(0x20).writePointer(zoneTypes[0]);
  const bldgVec = arena.alloc(16);
  new Ptr(bldgVec.base).writeU32(buildingId);
  new Ptr(zoneObj.base).add(0x1a8).writePointer(bldgVec.base);
  new Ptr(zoneObj.base).add(0x1b4).writeS32(1);
  zonePool.entries.add(zoneId * 16 + 8).writePointer(zoneObj.base);

  const bldgObj = arena.alloc(0x40);
  new Ptr(bldgObj.base).add(8).writeU32(buildingId);
  new Ptr(bldgObj.base).add(0x20).writePointer(bldgTypes[0]);
  buildingPool.entries.add(buildingId * 16 + 8).writePointer(bldgObj.base);

  // 5. Starbase + Design (CStarbase +0x884 / +0x880 preserved in 4.6.2; +0x874 / +0x870 poisoned)
  const starbaseId = 15, stationId = 16, sbQueueId = 31, designId = 80;
  const designPool = makePool(0x3359b10, 128);
  const starbasePool = makePool(0x335a1f8, 128);
  const designObj = arena.alloc(0x40);
  new Ptr(designObj.base).add(0x10).writeU32(designId);
  designPool.entries.add(designId * 16 + 8).writePointer(designObj.base);
  const starbaseObj = arena.alloc(0x900);
  new Ptr(starbaseObj.base).add(8).writeU32(starbaseId);
  new Ptr(starbaseObj.base).add(0x98).writeU32(stationId);
  new Ptr(starbaseObj.base).add(0x870).writeU32(99999);
  new Ptr(starbaseObj.base).add(0x874).writeU32(99999);
  new Ptr(starbaseObj.base).add(0x880).writeU32(sbQueueId);
  new Ptr(starbaseObj.base).add(0x884).writeU32(sbQueueId);
  starbasePool.entries.add(starbaseId * 16 + 8).writePointer(starbaseObj.base);

  const modDefaultType = arena.alloc(0x20);
  new Ptr(baseAddr + 0x3359000n).writePointer(modDefaultType.base);
  writeFlatDb(0x3357428, ['shipyard']);

  // 6. CGame / Player / Events (+0x634 options_count)
  const gameObj = arena.alloc(0x200);
  new Ptr(baseAddr + 0x3359b98n).writePointer(gameObj.base);
  const playerObj = arena.alloc(0x80);
  new Ptr(playerObj.base).add(0x5c).writeU32(0);

  const evtDef = arena.alloc(0x700);
  const evtIdText = 'test_event.1';
  const evtIdBuf = arena.alloc(32);
  arena.writeAscii(evtIdBuf.base, evtIdText);
  new Ptr(evtDef.base).add(0x20).writePointer(evtIdBuf.base);
  new Ptr(evtDef.base).add(0x30).writeU64(evtIdText.length);
  new Ptr(evtDef.base).add(0x38).writeU64(31);
  new Ptr(evtDef.base).add(0x634).writeS32(3);
  const evtHolder = arena.alloc(16);
  new Ptr(evtHolder.base).writePointer(evtDef.base);
  const evtEntry = arena.alloc(0x1a0);
  new Ptr(evtEntry.base).add(8).writePointer(evtHolder.base);
  new Ptr(evtEntry.base).add(0x180).writeS32(500);
  new Ptr(evtEntry.base).add(0x184).writeU32(0);
  const evtArr = arena.alloc(16);
  new Ptr(evtArr.base).writePointer(evtEntry.base);
  new Ptr(gameObj.base).add(0x180).writePointer(evtArr.base);
  new Ptr(gameObj.base).add(0x18c).writeS32(1);

  // 7. Country (+0x2038/+0x2044 policies, +0x2cb8/+0x2cc4 edicts), Policies (+0x320/+0x32c), Edicts, Leaders
  const countryPool = makePool(0x335a1e8, 32);
  const playerCountry = arena.alloc(0x3000);
  new Ptr(playerCountry.base).add(0x20).writeU32(0);
  const targetCountry = arena.alloc(0x100);
  new Ptr(targetCountry.base).add(0x20).writeU32(1);
  countryPool.entries.add(8).writePointer(playerCountry.base);
  countryPool.entries.add(16 + 8).writePointer(targetCountry.base);

  const [polGroup] = writeFlatDb(0x33574e8, ['war_philosophy']);
  const optA = makeNamedObj(0x20, 'unrestricted_wars');
  const optB = makeNamedObj(0x20, 'liberation_wars');
  const optArr = arena.alloc(16);
  new Ptr(optArr.base).add(0).writePointer(optA);
  new Ptr(optArr.base).add(8).writePointer(optB);
  polGroup.add(0x320).writePointer(optArr.base);
  polGroup.add(0x32c).writeS32(2);
  const activePol = arena.alloc(0x20);
  new Ptr(activePol.base).add(8).writePointer(polGroup);
  new Ptr(activePol.base).add(0x10).writePointer(optA);
  new Ptr(playerCountry.base).add(0x2038).writePointer(activePol.base);
  new Ptr(playerCountry.base).add(0x2044).writeS32(1);

  writeFlatDb(0x3357678, ['capacity_subsidies']);
  new Ptr(playerCountry.base).add(0x2cb8).writePointer(0n);
  new Ptr(playerCountry.base).add(0x2cc4).writeS32(0);

  const leaderPool = makePool(0x335a358, 32);
  const leaderObj = arena.alloc(0x40);
  new Ptr(leaderObj.base).add(0x20).writeU32(2);
  leaderPool.entries.add(2 * 16 + 8).writePointer(leaderObj.base);

  // 8. WarGoal DB (+0x58/+0x64) + declare war vtables
  writeFlatDb(0x33573e0, ['wg_conquest']);
  new Ptr(baseAddr + 0x25aad00n).add(0xa8).writePointer(baseAddr + 0xa4fde0n);
  new Ptr(baseAddr + 0x25aad00n).add(0xb0).writePointer(baseAddr + 0xa4fe00n);
  new Ptr(baseAddr + 0x25c0f40n).writePointer(baseAddr + 0x781640n);
  new Ptr(baseAddr + 0x25c0f40n).add(0x40).writePointer(baseAddr + 0x1ed5a60n);
  new Ptr(baseAddr + 0x25c0f40n).add(0x48).writePointer(baseAddr + 0x1ed59f0n);

  // 9. Governance structures (traditions, perks, council agenda, first contact, leader traits)
  const govVtables = [
    [0x25333d8n, 0x1caf90n, 0x796a20n, 0x796a90n],
    [0x2533490n, 0x1caf90n, 0x796c30n, 0x796ca0n],
    [0x2587e18n, 0x1cafd0n, 0x78cd70n, 0x78c840n],
    [0x2588320n, 0x1cafd0n, 0x78d440n, 0x78ce00n],
    [0x2587970n, 0x690db0n, 0x790260n, 0x790150n],
    [0x25c1168n, 0x792500n, 0x1ed6ab0n, 0x1ed65d0n],
  ];
  for (const [vt, dt, va, ex] of govVtables) {
    new Ptr(baseAddr + vt).writePointer(baseAddr + dt);
    new Ptr(baseAddr + vt).add(0x40).writePointer(baseAddr + va);
    new Ptr(baseAddr + vt).add(0x48).writePointer(baseAddr + ex);
  }
  const [tradAdopt, tradOk, tradActuallyPerk] = writeFlatDb(0x3357710, [
    'tr_discovery_adopt', 'tr_discovery_to_boldly_go', 'tr_bad_perk_kind',
  ], 0x200);
  tradAdopt.add(0x71).writeU8(0);
  tradAdopt.add(0x80).writeU32(1);
  tradOk.add(0x71).writeU8(0);
  tradOk.add(0x80).writeU32(1);
  tradActuallyPerk.add(0x71).writeU8(0);
  tradActuallyPerk.add(0x80).writeU32(2);

  const [catDisc] = writeFlatDb(0x33573e8, ['tradition_discovery'], 0x200);
  catDisc.add(0x71).writeU8(0);
  catDisc.add(0x190).writePointer(tradAdopt);

  const [perkOk, perkBadKind] = writeFlatDb(0x3357708, [
    'ap_technological_ascendancy', 'ap_bad_trad_kind',
  ], 0x200);
  perkOk.add(0x71).writeU8(0);
  perkOk.add(0x80).writeU32(2);
  perkBadKind.add(0x71).writeU8(0);
  perkBadKind.add(0x80).writeU32(1);

  const govObj = arena.alloc(0x100);
  const nullAgenda = arena.alloc(0x80);
  const activeAgenda = arena.alloc(0x80);
  new Ptr(baseAddr + 0x3358230n).writePointer(nullAgenda.base);
  new Ptr(activeAgenda.base).add(0x71).writeU8(0);
  new Ptr(govObj.base).add(0x60).writePointer(activeAgenda.base);
  new Ptr(govObj.base).add(0x68).writeS64(500000n);
  new Ptr(playerCountry.base).add(0x1db0).writePointer(govObj.base);

  const fcPool = makePool(0x335a108, 32);
  const fcOk = arena.alloc(0x340);
  new Ptr(fcOk.base).add(0x08).writeU32(3);
  new Ptr(fcOk.base).add(0x30).writeU32(0);
  new Ptr(fcOk.base).add(0x320).writeU8(1);
  fcPool.entries.add(3 * 16 + 8).writePointer(fcOk.base);

  const fcOtherOwner = arena.alloc(0x340);
  new Ptr(fcOtherOwner.base).add(0x08).writeU32(4);
  new Ptr(fcOtherOwner.base).add(0x30).writeU32(1);
  new Ptr(fcOtherOwner.base).add(0x320).writeU8(1);
  fcPool.entries.add(4 * 16 + 8).writePointer(fcOtherOwner.base);

  const fcDone = arena.alloc(0x340);
  new Ptr(fcDone.base).add(0x08).writeU32(5);
  new Ptr(fcDone.base).add(0x30).writeU32(0);
  new Ptr(fcDone.base).add(0x320).writeU8(2);
  fcPool.entries.add(5 * 16 + 8).writePointer(fcDone.base);

  const traitDb = arena.alloc(0x100);
  new Ptr(baseAddr + 0x33579e8n).writePointer(traitDb.base);
  const traitCandidate = arena.alloc(0x40);
  const traitNotOffered = arena.alloc(0x40);
  const leaderPool2 = arena.alloc(16);
  new Ptr(leaderPool2.base).writePointer(traitCandidate.base);
  new Ptr(leaderObj.base).add(0x74c).writeS32(1);
  new Ptr(leaderObj.base).add(0x758).writePointer(0n);
  new Ptr(leaderObj.base).add(0x764).writeS32(0);
  new Ptr(leaderObj.base).add(0x770).writePointer(leaderPool2.base);
  new Ptr(leaderObj.base).add(0x77c).writeS32(1);

  const calls = { loadFile: [], dispatched: [], diploCreate: [], eventOpt: [], cleanup: [],
                  govValidateDeny: false, destroyed: [] };
  const hooks = {};
  let exportsObj = null;
  const rpc = {};
  Object.defineProperty(rpc, 'exports', { get() { return exportsObj; }, set(v) { exportsObj = v; } });

  function nfHandler(addrPtr) {
    const rva = Number(addrPtr.addr - baseAddr);
    return function(...args) {
      if (rva === 0xfed5d0) return args[0]; // dumpState
      if (rva === 0x1797c0 || rva === 0x174470) return undefined; // cleanResult / cleanString
      if (rva === 0x1742f0) { // assignString(dst, cstr, len)
        const dst = args[0], s = args[1].readUtf8String(Number(args[2]));
        const buf = arena.alloc(Math.max(32, s.length + 1));
        arena.writeAscii(buf.base, s);
        dst.add(0x10).writePointer(buf.base);
        dst.add(0x20).writeU64(s.length);
        dst.add(0x28).writeU64(s.length + 15);
        return dst;
      }
      if (rva === 0x5295d0) {
        calls.loadFile.push({
          mgrOffset: Number(args[0].addr - evtMgr.base),
          filename: args[1].readUtf8String(),
          flag1: args[2],
          flag2: args[3],
        });
        return undefined;
      }
      if (rva === 0xdeb860) return new Ptr(ownerObj.base); // resolveOwner
      if (rva === getOwnerRva) { args[1].writeU32(0); return args[1]; }
      if (rva === 0xf5e5f0) { args[0].writeU32(0); return args[0]; } // shipyardOwner
      if (rva === 0x2e8bd0) return new Ptr(playerObj.base); // qsLocalPlayer
      if (rva === 0x789a10) { // buildable_zone
        const p = new Ptr(arena.alloc(0x40).base);
        p.writePointer(baseAddr + 0x2585780n);
        return p;
      }
      if (rva === 0x789530) { // upgrade building
        const p = new Ptr(arena.alloc(0x40).base);
        p.writePointer(baseAddr + 0x2585990n);
        return p;
      }
      if (rva === 0xbde330) { // createQueue
        const p = new Ptr(arena.alloc(0x40).base);
        p.writePointer(baseAddr + 0x25b7800n);
        return p;
      }
      if (rva === 0x9e3c40) { // ship buildable
        const p = new Ptr(arena.alloc(0x600).base);
        p.add(0x534).writeS32(0);
        return p;
      }
      if (rva === 0xdf19c0) { args[0].sub(8).add(0x538).writeU32(args[1]); return undefined; }
      if (rva === 0x2981c0) { // starbase module buildable
        const p = new Ptr(arena.alloc(0x40).base);
        p.writePointer(baseAddr + 0x2532ee8n);
        p.add(8).writePointer(modDefaultType.base);
        p.add(0x10).writeU32(0xffffffff);
        p.add(0x14).writeU32(0xffffffff);
        return p;
      }
      if (rva === 0x21ecda0) return new Ptr(arena.alloc(args[0]).base); // qsAllocCommand
      if (rva === 0xaac5a0) { // qsConstructEventOption
        calls.eventOpt.push({ option: args[3], totalArgs: args.length });
        args[0].writePointer(baseAddr + 0x25a12b0n);
        args[0].add(0x20).writeS32(args[1].readPointer().add(8).readS32());
        args[0].add(0x24).writeS32(args[3]);
        args[0].add(0x28).writeS32(args[4]);
        args[0].add(0x2c).writeS32(args[5]);
        return args[0];
      }
      if (rva === 0x7a1d30 || rva === 0x7a1bf0) {
        return new Ptr(arena.alloc(0x80).base);
      }
      if (rva === 0xb01f50) { // qsCreateDiploPropose
        const p = new Ptr(arena.alloc(0x80).base);
        p.writePointer(baseAddr + 0x25ab810n);
        return p;
      }
      if (rva === 0xd02b10) { // qsCreateAssignLeader
        const p = new Ptr(arena.alloc(0x40).base);
        p.writePointer(baseAddr + 0x25c0f40n);
        p.add(0x20).writeU32(0xffffffff);
        p.add(0x24).writeU8(0);
        p.add(0x28).writeU32(10);
        p.add(0x2c).writeU32(0xffffffff);
        p.add(0x30).writeS32(0);
        p.add(0x34).writeU8(1);
        return p;
      }
      if (rva === 0xad1a40) { // qsCreateDiploAction
        calls.diploCreate.push(args[0]);
        const p = new Ptr(arena.alloc(0x100).base);
        p.writePointer(baseAddr + 0x25aad00n);
        p.add(0x40).writePointer(p);
        p.add(0x50).writePointer(baseAddr + 0x25922c8n);
        p.add(0x70).writePointer(baseAddr + 0x24e8370n);
        p.add(0x78).writePointer(0n);
        p.add(0x80).writeU64(0n);
        p.add(0x88).writeU32(0xffffffff);
        return p;
      }
      if (rva === 0xa4fde0) { args[0].add(0x20).writeU32(args[1].add(0x20).readU32()); return undefined; }
      if (rva === 0xa4fe00) { args[0].add(0x24).writeU32(args[1].add(0x20).readU32()); return undefined; }
      if (rva === 0x25b2f0 || rva === 0x25b340) {
        const p = new Ptr(arena.alloc(0x30).base);
        p.writePointer(baseAddr + (rva === 0x25b2f0 ? 0x25333d8n : 0x2533490n));
        p.add(0x20).writeU32(0xffffffff);
        return p;
      }
      if (rva === 0x7a1850 || rva === 0x7a18a0) {
        const p = new Ptr(arena.alloc(0x28).base);
        p.writePointer(baseAddr + (rva === 0x7a1850 ? 0x2587e18n : 0x2588320n));
        p.add(0x20).writeU32(0xffffffff);
        return p;
      }
      if (rva === 0x7a1cd0) {
        const p = new Ptr(arena.alloc(0x58).base);
        p.writePointer(baseAddr + 0x2587970n);
        p.add(0x48).writeU64(15);
        p.add(0x50).writeU32(0xffffffff);
        return p;
      }
      if (rva === 0xd02dd0) {
        const p = new Ptr(arena.alloc(0x58).base);
        p.writePointer(baseAddr + 0x25c1168n);
        p.add(0x20).writeU32(0xffffffff);
        p.add(0x24).writeU32(0xffffffff);
        p.add(0x50).writeU64(15);
        return p;
      }
      if (rva === 0x4e6da0) { // CCouncilAgenda::GetCost(agenda, outCost, country, 0)
        args[1].writeS64(1000000n);
        return args[1];
      }
      if (rva === 0x558b20) { // CLeaderTraitDatabase::Find(db, CString*)
        const cstr = args[1];
        const len = cstr.add(0x20).readU64().toNumber();
        const cap = cstr.add(0x28).readU64().toNumber();
        const name = (cap >= 16 ? cstr.add(0x10).readPointer() : cstr.add(0x10)).readUtf8String(len);
        if (name === 'leader_trait_offered') return new Ptr(traitCandidate.base);
        if (name === 'leader_trait_other') return new Ptr(traitNotOffered.base);
        return new Ptr(0n);
      }
      if (rva === 0x1caf90 || rva === 0x1cafd0 || rva === 0x690db0 || rva === 0x792500 || rva === 0x781640) {
        calls.destroyed.push(rva);
        return undefined;
      }
      if (rva === 0x796a20 || rva === 0x796c30 || rva === 0x78cd70 || rva === 0x78d440 ||
          rva === 0x790260 || rva === 0x1ed6ab0) {
        if (calls.govValidateDeny) return 0;
        return 1;
      }
      if (rva === 0xbdc3b0 || rva === 0xaad360 || rva === 0x7904c0 || rva === 0x78f900 ||
          rva === 0x1ed5a60 || rva === 0xaffbf0) return calls.govValidateDeny ? 0 : 1;
      if (rva === 0x690730) { // dispatch
        const cmd = args[0];
        const vtable = cmd.readPointer().addr - baseAddr;
        const entry = { vtableRva: Number(vtable), queueCmdPayload: null, zoneSlotWritten: null,
                        envoyAssignment: null, diploGoalSet: null, starbaseSlotWritten: null,
                        govFields: null };
        if (vtable === 0x25b7800n) {
          const payload = cmd.add(0x20).readPointer();
          entry.queueCmdPayload = Number(payload.readPointer().addr - baseAddr);
          if (entry.queueCmdPayload === 0x2585780) entry.zoneSlotWritten = payload.add(0x18).readU32();
          if (entry.queueCmdPayload === 0x2532ee8) entry.starbaseSlotWritten = payload.add(0x14).readU32();
        } else if (vtable === 0x25c0f40n) {
          entry.envoyAssignment = cmd.add(0x28).readU32();
          entry.govFields = {
            envoy: cmd.add(0x20).readU32(), locType: cmd.add(0x24).readU8(),
            assignment: cmd.add(0x28).readU32(), target: cmd.add(0x2c).readU32(),
          };
        } else if (vtable === 0x25333d8n || vtable === 0x2533490n) {
          entry.govFields = {
            country: cmd.add(0x20).readU32(),
            targetPtr: cmd.add(0x28).readPointer().toString(),
          };
        } else if (vtable === 0x2587970n) {
          const len = cmd.add(0x40).readU64().toNumber();
          const cap = cmd.add(0x48).readU64().toNumber();
          const txt = (cap >= 16 ? cmd.add(0x30).readPointer() : cmd.add(0x30)).readUtf8String(len);
          entry.govFields = { country: cmd.add(0x50).readU32(), agenda: txt };
        } else if (vtable === 0x25c1168n) {
          const len = cmd.add(0x48).readU64().toNumber();
          const cap = cmd.add(0x50).readU64().toNumber();
          const txt = (cap >= 16 ? cmd.add(0x38).readPointer() : cmd.add(0x38)).readUtf8String(len);
          entry.govFields = { leader: cmd.add(0x20).readU32(), country: cmd.add(0x24).readU32(), trait: txt };
        }
        calls.dispatched.push(entry);
        return undefined;
      }
      return new Ptr(arena.alloc(0x40).base);
    };
  }

  const sandbox = {
    Process: {
      id: 1234,
      getModuleByName() {
        const base = new Ptr(baseAddr);
        return { base, getExportByName: () => base, findExportByName: () => base };
      },
      getCurrentThreadId: () => 1,
    },
    NativeFunction: function (addr) { return nfHandler(addr); },
    NativeCallback: function () { return new Ptr(0n); },
    Memory: {
      alloc: (n) => new Ptr(arena.alloc(n).base),
      allocUtf8String: (s) => { const sl = arena.alloc(Buffer.byteLength(s) + 1); arena.writeAscii(sl.base, s); return new Ptr(sl.base); },
    },
    Interceptor: { attach: (addr, cb) => { hooks[Number(addr.addr - baseAddr)] = cb; return { detach() {} }; } },
    ptr: (x) => new Ptr(x),
    NULL: new Ptr(0n),
    send() {},
    console,
    rpc,
  };
  new vm.Script(job.source, { filename: 'native_462.js' }).runInContext(vm.createContext(sandbox));
  const onLeave = hooks[0xfeb3d0].onLeave;
  onLeave(); // bind gameThread = 1

  let tokIdx = 1;
  const tok = () => String(tokIdx++).padStart(32, 'a');
  function execReq(req) {
    const t = tok();
    const payload = Object.assign({}, req, { country_id: '0', token: t });
    exportsObj.enqueue(payload);
    onLeave();
    return exportsObj.result(t);
  }

  const results = {};
  results.techFound = exportsObj.lookup('tech_lasers_1');
  results.techMissing = exportsObj.lookup('tech_lasers_2');
  results.obs = execReq({ kind: 'request_observation' });
  results.attached = execReq({ kind: 'load_attached_events' });
  results.loadFile = calls.loadFile;
  results.convertEmptyNoSlotId = execReq({
    kind: 'convert_zone', planet_id: String(planetId), colony_id: String(colonyId),
    queue_id: String(queueId), district_id: String(districtId), slot_index: 0,
    target_zone: 'zone_research',
  });
  results.convertOccWithSlotId = execReq({
    kind: 'convert_zone', planet_id: String(planetId), colony_id: String(colonyId),
    queue_id: String(queueId), district_id: String(districtId), slot_index: 1,
    zone_slot_id: String(occupiedSlotHandle), zone_id: String(zoneId),
    source_zone: 'zone_city', target_zone: 'zone_research',
  });
  results.convertMismatchSlotId = execReq({
    kind: 'convert_zone', planet_id: String(planetId), colony_id: String(colonyId),
    queue_id: String(queueId), district_id: String(districtId), slot_index: 1,
    zone_slot_id: String(emptySlotHandle), zone_id: String(zoneId),
    source_zone: 'zone_city', target_zone: 'zone_research',
  });
  results.upgradeBldg = execReq({
    kind: 'upgrade_building', planet_id: String(planetId), colony_id: String(colonyId),
    queue_id: String(queueId), district_id: String(districtId), slot_index: 1,
    zone_slot_id: String(occupiedSlotHandle), zone_id: String(zoneId),
    source_zone: 'zone_city', building_id: String(buildingId),
    source_building: 'building_lab_1', target_building: 'building_lab_2',
  });
  results.queueShip = execReq({
    kind: 'queue_ship', design_id: String(designId), starbase_id: String(starbaseId),
    station_id: String(stationId), queue_id: String(sbQueueId),
  });
  results.queueStarbaseMod = execReq({
    kind: 'queue_starbase_module', starbase_id: String(starbaseId),
    station_id: String(stationId), queue_id: String(sbQueueId), slot: '0', module_id: 'shipyard',
  });
  results.eventOk = execReq({
    kind: 'choose_event_option', player_event_id: '500', event_id: 'test_event.1', option_index: '2',
  });
  results.eventOutOfBounds = execReq({
    kind: 'choose_event_option', player_event_id: '500', event_id: 'test_event.1', option_index: '3',
  });
  results.setPolicy = execReq({
    kind: 'set_policy', policy: 'war_philosophy', current_option: 'unrestricted_wars', option: 'liberation_wars',
  });
  results.activateEdict = execReq({ kind: 'activate_edict', edict: 'capacity_subsidies' });
  results.improveRelations = execReq({ kind: 'improve_relations', target_country_id: '1', leader_id: '2' });
  results.declareWar = execReq({ kind: 'declare_war', target_country_id: '1', war_goal: 'wg_conquest' });

  // Verify GameSession.save_manager missing blocks observation
  new Ptr(session.base).add(0x1080).writePointer(0n);
  results.obsNoSaveMgr = execReq({ kind: 'request_observation' });

  results.calls = calls;
  return results;
}

function runGovernanceSuite() {
  const baseSuite = runFunctionalSuite();
  return baseSuite;
}

function runGovStandalone() {
  const arena = new Arena();
  const Ptr = makePtrClass(arena);
  const baseAddr = 0x140000000n;
  installSignatures(arena, baseAddr, job.signatures);
  arena.alloc(0x100000, baseAddr + 0x3300000n);
  arena.alloc(0x100000, baseAddr + 0x2500000n);
  arena.alloc(0x40000, baseAddr + 0x24e0000n);

  function writeFlatDb(globalRva, keys, extraSize = 0x200) {
    const db = arena.alloc(0x80);
    const ptrArr = arena.alloc(Math.max(1, keys.length) * 8);
    const objs = keys.map((k, idx) => {
      const obj = arena.alloc(extraSize);
      const p = new Ptr(obj.base);
      const text = arena.alloc(k.length + 4);
      arena.writeAscii(text.base, k);
      p.add(0x20).writePointer(text.base);
      p.add(0x30).writeU64(k.length);
      p.add(0x38).writeU64(Math.max(31, k.length + 1));
      new Ptr(ptrArr.base).add(idx * 8).writePointer(p);
      return p;
    });
    new Ptr(db.base).add(0x58).writePointer(ptrArr.base);
    new Ptr(db.base).add(0x64).writeU32(keys.length);
    new Ptr(baseAddr + BigInt(globalRva)).writePointer(db.base);
    return objs;
  }
  function makePool(globalRva, maxEntries) {
    const pool = arena.alloc(0x40);
    const entries = arena.alloc(maxEntries * 16);
    new Ptr(pool.base).add(0x18).writePointer(entries.base);
    new Ptr(pool.base).add(0x20).writeU32(maxEntries);
    new Ptr(baseAddr + BigInt(globalRva)).writePointer(pool.base);
    return { entries: new Ptr(entries.base) };
  }

  const session = arena.alloc(0x1200);
  new Ptr(session.base).add(0x594).writeU8(1);
  new Ptr(session.base).add(0x595).writeU8(0);
  new Ptr(baseAddr + 0x335a3d8n).writePointer(session.base);

  const countryPool = makePool(0x335a1e8, 16);
  const playerCountry = arena.alloc(0x3000);
  new Ptr(playerCountry.base).add(0x20).writeU32(0);
  countryPool.entries.add(8).writePointer(playerCountry.base);

  const govVtables = [
    [0x25333d8n, 0x1caf90n, 0x796a20n, 0x796a90n],
    [0x2533490n, 0x1caf90n, 0x796c30n, 0x796ca0n],
    [0x2587e18n, 0x1cafd0n, 0x78cd70n, 0x78c840n],
    [0x2588320n, 0x1cafd0n, 0x78d440n, 0x78ce00n],
    [0x2587970n, 0x690db0n, 0x790260n, 0x790150n],
    [0x25c1168n, 0x792500n, 0x1ed6ab0n, 0x1ed65d0n],
    [0x25c0f40n, 0x781640n, 0x1ed5a60n, 0x1ed59f0n],
  ];
  for (const [vt, dt, va, ex] of govVtables) {
    new Ptr(baseAddr + vt).writePointer(baseAddr + dt);
    new Ptr(baseAddr + vt).add(0x40).writePointer(baseAddr + va);
    new Ptr(baseAddr + vt).add(0x48).writePointer(baseAddr + ex);
  }

  const [tradAdopt, tradOk, tradBadKind] = writeFlatDb(0x3357710, [
    'tr_discovery_adopt', 'tr_discovery_to_boldly_go', 'tr_wrong_kind',
  ]);
  tradAdopt.add(0x71).writeU8(0); tradAdopt.add(0x80).writeU32(1);
  tradOk.add(0x71).writeU8(0); tradOk.add(0x80).writeU32(1);
  tradBadKind.add(0x71).writeU8(0); tradBadKind.add(0x80).writeU32(2);

  const [catDisc] = writeFlatDb(0x33573e8, ['tradition_discovery']);
  catDisc.add(0x71).writeU8(0);
  catDisc.add(0x190).writePointer(tradAdopt);

  const [perkOk, perkBadKind] = writeFlatDb(0x3357708, [
    'ap_technological_ascendancy', 'ap_wrong_kind',
  ]);
  perkOk.add(0x71).writeU8(0); perkOk.add(0x80).writeU32(2);
  perkBadKind.add(0x71).writeU8(0); perkBadKind.add(0x80).writeU32(1);

  const govObj = arena.alloc(0x100);
  const nullAgenda = arena.alloc(0x80);
  const activeAgenda = arena.alloc(0x80);
  new Ptr(baseAddr + 0x3358230n).writePointer(nullAgenda.base);
  new Ptr(activeAgenda.base).add(0x71).writeU8(0);
  new Ptr(govObj.base).add(0x60).writePointer(activeAgenda.base);
  new Ptr(govObj.base).add(0x68).writeS64(500000n);
  new Ptr(playerCountry.base).add(0x1db0).writePointer(govObj.base);

  const leaderPool = makePool(0x335a358, 16);
  const leaderObj = arena.alloc(0x800);
  new Ptr(leaderObj.base).add(0x20).writeU32(2);
  leaderPool.entries.add(2 * 16 + 8).writePointer(leaderObj.base);

  const fcPool = makePool(0x335a108, 16);
  const fcOk = arena.alloc(0x340);
  new Ptr(fcOk.base).add(0x08).writeU32(3);
  new Ptr(fcOk.base).add(0x30).writeU32(0);
  new Ptr(fcOk.base).add(0x320).writeU8(1);
  fcPool.entries.add(3 * 16 + 8).writePointer(fcOk.base);
  const fcWrongOwner = arena.alloc(0x340);
  new Ptr(fcWrongOwner.base).add(0x08).writeU32(4);
  new Ptr(fcWrongOwner.base).add(0x30).writeU32(1);
  new Ptr(fcWrongOwner.base).add(0x320).writeU8(1);
  fcPool.entries.add(4 * 16 + 8).writePointer(fcWrongOwner.base);
  const fcFinished = arena.alloc(0x340);
  new Ptr(fcFinished.base).add(0x08).writeU32(5);
  new Ptr(fcFinished.base).add(0x30).writeU32(0);
  new Ptr(fcFinished.base).add(0x320).writeU8(2);
  fcPool.entries.add(5 * 16 + 8).writePointer(fcFinished.base);

  const traitDb = arena.alloc(0x100);
  new Ptr(baseAddr + 0x33579e8n).writePointer(traitDb.base);
  const traitOffered = arena.alloc(0x40);
  const traitOther = arena.alloc(0x40);
  const traitArr = arena.alloc(16);
  new Ptr(traitArr.base).writePointer(traitOffered.base);
  new Ptr(leaderObj.base).add(0x74c).writeS32(1);
  new Ptr(leaderObj.base).add(0x758).writePointer(0n);
  new Ptr(leaderObj.base).add(0x764).writeS32(0);
  new Ptr(leaderObj.base).add(0x770).writePointer(traitArr.base);
  new Ptr(leaderObj.base).add(0x77c).writeS32(1);

  const state = { denyValid: false, dispatched: [], destroyed: [], getCostCalls: 0, findTraitCalls: 0 };
  let exportsObj = null;
  const rpc = {};
  Object.defineProperty(rpc, 'exports', { get() { return exportsObj; }, set(v) { exportsObj = v; } });

  function nf(addrPtr) {
    const rva = Number(addrPtr.addr - baseAddr);
    return function(...args) {
      if (rva === 0x1742f0) { // assignString
        const dst = args[0], s = args[1].readUtf8String(Number(args[2]));
        const buf = arena.alloc(Math.max(32, s.length + 1));
        arena.writeAscii(buf.base, s);
        dst.add(0x10).writePointer(buf.base);
        dst.add(0x20).writeU64(s.length);
        dst.add(0x28).writeU64(Math.max(31, s.length + 1));
        return dst;
      }
      if (rva === 0x174470 || rva === 0x1797c0) return undefined;
      if (rva === 0x25b2f0 || rva === 0x25b340) {
        const p = new Ptr(arena.alloc(0x30).base);
        p.writePointer(baseAddr + (rva === 0x25b2f0 ? 0x25333d8n : 0x2533490n));
        p.add(0x20).writeU32(0xffffffff);
        return p;
      }
      if (rva === 0x7a1850 || rva === 0x7a18a0) {
        const p = new Ptr(arena.alloc(0x28).base);
        p.writePointer(baseAddr + (rva === 0x7a1850 ? 0x2587e18n : 0x2588320n));
        p.add(0x20).writeU32(0xffffffff);
        return p;
      }
      if (rva === 0x7a1cd0) {
        const p = new Ptr(arena.alloc(0x58).base);
        p.writePointer(baseAddr + 0x2587970n);
        p.add(0x48).writeU64(15);
        p.add(0x50).writeU32(0xffffffff);
        return p;
      }
      if (rva === 0xd02b10) {
        const p = new Ptr(arena.alloc(0x38).base);
        p.writePointer(baseAddr + 0x25c0f40n);
        p.add(0x20).writeU32(0xffffffff); p.add(0x24).writeU8(0);
        p.add(0x28).writeU32(10); p.add(0x2c).writeU32(0xffffffff);
        p.add(0x30).writeS32(0); p.add(0x34).writeU8(1);
        return p;
      }
      if (rva === 0xd02dd0) {
        const p = new Ptr(arena.alloc(0x58).base);
        p.writePointer(baseAddr + 0x25c1168n);
        p.add(0x20).writeU32(0xffffffff); p.add(0x24).writeU32(0xffffffff);
        p.add(0x50).writeU64(15);
        return p;
      }
      if (rva === 0x4e6da0) { state.getCostCalls++; args[1].writeS64(1000000n); return args[1]; }
      if (rva === 0x558b20) {
        state.findTraitCalls++;
        const cs = args[1];
        const l = cs.add(0x20).readU64().toNumber();
        const cap = cs.add(0x28).readU64().toNumber();
        const nm = (cap >= 16 ? cs.add(0x10).readPointer() : cs.add(0x10)).readUtf8String(l);
        if (nm === 'trait_leader_offered') return new Ptr(traitOffered.base);
        if (nm === 'trait_leader_unoffered') return new Ptr(traitOther.base);
        return new Ptr(0n);
      }
      if (rva === 0x1caf90 || rva === 0x1cafd0 || rva === 0x690db0 || rva === 0x792500 || rva === 0x781640) {
        state.destroyed.push(rva); return undefined;
      }
      if ([0x796a20, 0x796c30, 0x78cd70, 0x78d440, 0x790260, 0x1ed5a60, 0x1ed6ab0].includes(rva)) {
        return state.denyValid ? 0 : 1;
      }
      if (rva === 0x690730) {
        const cmd = args[0];
        const vt = Number(cmd.readPointer().addr - baseAddr);
        const rec = { vtable: vt };
        if (vt === 0x25333d8 || vt === 0x2533490) {
          rec.country = cmd.add(0x20).readU32();
          rec.targetPtr = cmd.add(0x28).readPointer().toString();
        } else if (vt === 0x2587e18 || vt === 0x2588320) {
          rec.country = cmd.add(0x20).readU32();
        } else if (vt === 0x2587970) {
          const l = cmd.add(0x40).readU64().toNumber();
          const c = cmd.add(0x48).readU64().toNumber();
          rec.agenda = (c >= 16 ? cmd.add(0x30).readPointer() : cmd.add(0x30)).readUtf8String(l);
          rec.country = cmd.add(0x50).readU32();
        } else if (vt === 0x25c0f40) {
          rec.envoy = cmd.add(0x20).readU32(); rec.locType = cmd.add(0x24).readU8();
          rec.assignment = cmd.add(0x28).readU32(); rec.target = cmd.add(0x2c).readU32();
          rec.position = cmd.add(0x30).readS32(); rec.flag = cmd.add(0x34).readU8();
        } else if (vt === 0x25c1168) {
          const l = cmd.add(0x48).readU64().toNumber();
          const c = cmd.add(0x50).readU64().toNumber();
          rec.leader = cmd.add(0x20).readU32(); rec.country = cmd.add(0x24).readU32();
          rec.trait = (c >= 16 ? cmd.add(0x38).readPointer() : cmd.add(0x38)).readUtf8String(l);
        }
        state.dispatched.push(rec);
        return undefined;
      }
      return new Ptr(arena.alloc(0x40).base);
    };
  }

  const sandbox = {
    Process: {
      id: 1234,
      getModuleByName: () => { const b = new Ptr(baseAddr); return { base: b, getExportByName: () => b, findExportByName: () => b }; },
      getCurrentThreadId: () => 1,
    },
    NativeFunction: function (a) { return nf(a); },
    NativeCallback: function () { return new Ptr(0n); },
    Memory: {
      alloc: (n) => new Ptr(arena.alloc(n).base),
      allocUtf8String: (s) => { const sl = arena.alloc(Buffer.byteLength(s) + 1); arena.writeAscii(sl.base, s); return new Ptr(sl.base); },
    },
    Interceptor: { attach: () => ({ detach() {} }) },
    ptr: (x) => new Ptr(x),
    NULL: new Ptr(0n),
    send() {},
    console,
    rpc,
  };
  new vm.Script(job.source, { filename: 'native_462.js' }).runInContext(vm.createContext(sandbox));
  const sub = exportsObj.submitGovernance;
  let seq = 1;
  const tok = () => 'gov-' + String(seq++);

  const out = {};
  out.tradAdoptOk = sub({ kind: 'adopt_tradition_category', country_id: '0', category_id: 'tradition_discovery', token: tok() });
  out.tradActivateBadKind = sub({ kind: 'activate_tradition', country_id: '0', tradition_id: 'tr_wrong_kind', token: tok() });
  out.tradActivateOk = sub({ kind: 'activate_tradition', country_id: '0', tradition_id: 'tr_discovery_to_boldly_go', token: tok() });
  out.perkBadKind = sub({ kind: 'activate_ascension_perk', country_id: '0', perk_id: 'ap_wrong_kind', token: tok() });
  out.perkOk = sub({ kind: 'activate_ascension_perk', country_id: '0', perk_id: 'ap_technological_ascendancy', token: tok() });

  out.agendaInsufficientProgress = sub({ kind: 'finish_council_agenda', country_id: '0', early: false, token: tok() });
  out.agendaEarlyOk = sub({ kind: 'finish_council_agenda', country_id: '0', early: true, token: tok() });
  new Ptr(govObj.base).add(0x68).writeS64(1000000n);
  out.agendaNormalOk = sub({ kind: 'finish_council_agenda', country_id: '0', early: false, token: tok() });
  new Ptr(govObj.base).add(0x60).writePointer(nullAgenda.base);
  out.agendaNullSentinel = sub({ kind: 'finish_council_agenda', country_id: '0', early: true, token: tok() });

  out.setAgendaOk = sub({ kind: 'set_council_agenda', country_id: '0', agenda_id: 'agenda_infinite_creation', token: tok() });

  out.fcWrongOwner = sub({ kind: 'assign_envoy_first_contact', country_id: '0', envoy_id: '2', first_contact_id: '4', token: tok() });
  out.fcCompleted = sub({ kind: 'assign_envoy_first_contact', country_id: '0', envoy_id: '2', first_contact_id: '5', token: tok() });
  out.fcOk = sub({ kind: 'assign_envoy_first_contact', country_id: '0', envoy_id: '2', first_contact_id: '3', token: tok() });
  out.unassignOk = sub({ kind: 'unassign_envoy', country_id: '0', envoy_id: '2', token: tok() });

  out.traitNotInPool = sub({ kind: 'pick_leader_trait', country_id: '0', leader_id: '2', trait_id: 'trait_leader_unoffered', token: tok() });
  out.traitOk = sub({ kind: 'pick_leader_trait', country_id: '0', leader_id: '2', trait_id: 'trait_leader_offered', token: tok() });
  new Ptr(leaderObj.base).add(0x74c).writeS32(0);
  out.traitNoPendingPicks = sub({ kind: 'pick_leader_trait', country_id: '0', leader_id: '2', trait_id: 'trait_leader_offered', token: tok() });

  // IsValid denial triggers destroyUnsubmitted + blocked status
  state.denyValid = true;
  out.invalidAgendaRejected = sub({ kind: 'set_council_agenda', country_id: '0', agenda_id: 'agenda_denied', token: tok() });
  state.denyValid = false;

  // Idempotency and conflict on token reuse
  const idempToken = 'fixed-gov-token-1';
  out.idempFirst = sub({ kind: 'unassign_envoy', country_id: '0', envoy_id: '2', token: idempToken });
  out.idempSecond = sub({ kind: 'unassign_envoy', country_id: '0', envoy_id: '2', token: idempToken });
  try {
    sub({ kind: 'set_council_agenda', country_id: '0', agenda_id: 'agenda_other', token: idempToken });
  } catch (e) {
    out.idempConflictErr = String(e && e.message);
  }

  // Empty token / bad country rejected with thrown Error
  try { sub({ kind: 'unassign_envoy', country_id: '0', envoy_id: '2', token: '' }); } catch (e) { out.emptyTokenErr = String(e && e.message); }
  try { sub({ kind: 'unassign_envoy', country_id: '1', envoy_id: '2', token: tok() }); } catch (e) { out.badCountryErr = String(e && e.message); }

  // Unpaused game blocks safely
  new Ptr(session.base).add(0x594).writeU8(0);
  out.unpausedBlocked = sub({ kind: 'unassign_envoy', country_id: '0', envoy_id: '2', token: tok() });

  out.state = state;
  out.expectedAdoptPtr = tradAdopt.toString();
  out.expectedTradPtr = tradOk.toString();
  out.expectedPerkPtr = perkOk.toString();
  return out;
}

if (job.mode === 'guard') {
  process.stdout.write(JSON.stringify(job.cases.map(runGuardCheck)));
} else if (job.mode === 'governance') {
  process.stdout.write(JSON.stringify(runGovStandalone()));
} else {
  process.stdout.write(JSON.stringify(runFunctionalSuite()));
}
"""


def _run_node(job: dict) -> dict | list:
    with tempfile.TemporaryDirectory() as tmp:
        harness_path = Path(tmp) / "harness_462.js"
        harness_path.write_text(NODE_VM_462_HARNESS, encoding="utf-8")
        completed = subprocess.run(
            ["node", str(harness_path)],
            input=json.dumps(job),
            text=True,
            capture_output=True,
            check=True,
            timeout=30,
        )
        return json.loads(completed.stdout)


def _code_hex_tokens(js_source: str) -> list[int]:
    return [
        int(match.group(0), 16)
        for match in np462._JS_TOKEN.finditer(js_source)
        if match.group(0).startswith(("0x", "0X"))
    ]


def test_462_build_selection_and_rejection(tmp_path: Path):
    assert CORONA is not None
    assert CORONA.sha256 == np462.CORONA_BOREALIS_462_SHA256
    assert (CORONA.game_version, CORONA.observation_only) == ("Corona Borealis v4.6.2", False)
    assert "Corona Borealis v4.6.2" in native_builds.supported_versions()

    # Exact SHA-256 selection vs single-byte mutation rejection
    fake_exe = tmp_path / "stellaris.exe"
    fake_exe.write_bytes(b"test")
    assert native_builds.build_for_hash(CORONA.sha256) is CORONA
    assert native_builds.build_for_hash(CORONA.sha256[:-1] + "9") is None

    forged = [
        native_builds.NativeBuild(CORONA.sha256, "Corona Borealis v4.6.2", True),
        native_builds.NativeBuild(CORONA.sha256, "Cygnus v4.5.2", False),
        native_builds.NativeBuild("1" * 64, "Corona Borealis v4.6.2", False),
    ]
    for bad in forged:
        with pytest.raises(ValueError, match="Unreviewed native profile"):
            native_builds.render_native_source(bad, PACKAGE_DIR)


def test_462_rendered_js_has_no_stale_rvas_or_tokens():
    rendered = native_builds.render_native_source(CORONA, PACKAGE_DIR)
    assert len(np462._RVA_462) == 152
    assert len(np462._SIGNATURES_462) == 102
    assert "This build permits observation, pause and checkpoints only" not in rendered
    assert "load_attached_events" in rendered
    assert "zone_slot_id" in rendered
    assert "rpc.exports.submitGovernance = submitGovernance;" in rendered

    # Legacy 4.5.2 and Cygnus 4.5.3 must never include native_governance.js
    for other_sha in (native_builds.LEGACY_SHA256, native_builds.CYGNUS_453_SHA256):
        other = native_builds.build_for_hash(other_sha)
        assert other is not None
        other_js = native_builds.render_native_source(other, PACKAGE_DIR)
        assert "submitGovernance" not in other_js

    # Every signature is embedded in the guard preamble
    for rva, hx in np462._SIGNATURES_462:
        assert f'[0x{rva:x}, "{hx}"]' in rendered

    # Split off the preamble guard so we only audit code tokens in the agent body
    _, found, body = rendered.partition(GUARD_ERROR + "');\n} }\n")
    assert found
    code_tokens = set(_code_hex_tokens(body))

    stale_rvas = set(np462._RVA_462) | {0x3F3C50}
    assert not (code_tokens & stale_rvas), f"Residual 4.5.2 RVAs: {sorted(hex(x) for x in code_tokens & stale_rvas)}"

    expected_rvas = set(np462._RVA_462.values()) | np462._EXTRA_462_RVAS | np462._GOVERNANCE_462_RVAS
    assert expected_rvas <= code_tokens

    unmapped = {
        tok for tok in code_tokens
        if tok > 0x150000 and tok not in expected_rvas and tok not in np462._ALLOWED_LARGE_HEX
    }
    assert not unmapped, f"Unmapped large hex tokens: {sorted(hex(x) for x in unmapped)}"

    old_diplo = {old for old, _, _ in np462._DIPLO_TOKENS_462}
    new_diplo = {new for _, new, _ in np462._DIPLO_TOKENS_462}
    assert not (code_tokens & old_diplo)
    assert new_diplo <= code_tokens


def test_462_transforms_fail_loudly_when_targets_change(tmp_path: Path):
    all_names = native_builds.SOURCES + native_builds.LEGACY_ONLY_SOURCES + native_builds.CORONA_462_ONLY_SOURCES
    for name in all_names:
        (tmp_path / name).write_text((PACKAGE_DIR / name).read_text(encoding="utf-8"), encoding="utf-8")

    # Break an exact struct transform count
    research = tmp_path / "native_research.js"
    research.write_text(research.read_text(encoding="utf-8").replace("state.add(0xf90)", "state.add(0xfff)", 1),
                        encoding="utf-8")
    with pytest.raises(ValueError, match="4.6.2 transform mismatch for GameSession.save_manager"):
        native_builds.render_native_source(CORONA, tmp_path)

    # Restore and inject an unmapped large hex constant in code
    research.write_text((PACKAGE_DIR / "native_research.js").read_text(encoding="utf-8") + "\nconst bad = 0x1234567;\n",
                        encoding="utf-8")
    with pytest.raises(ValueError, match="Unmapped 4.6.2 RVA token"):
        native_builds.render_native_source(CORONA, tmp_path)

    # Restore research and inject unmapped RVA in native_governance.js
    research.write_text((PACKAGE_DIR / "native_research.js").read_text(encoding="utf-8"), encoding="utf-8")
    gov = tmp_path / "native_governance.js"
    gov.write_text((PACKAGE_DIR / "native_governance.js").read_text(encoding="utf-8") + "\nconst x = 0x2222222;\n",
                   encoding="utf-8")
    with pytest.raises(ValueError, match="Unmapped 4.6.2 RVA token in governance JS code"):
        native_builds.render_native_source(CORONA, tmp_path)


@SKIP_NODE
def test_462_node_vm_syntax_and_signature_guard():
    rendered = native_builds.render_native_source(CORONA, PACKAGE_DIR)
    sigs = [[rva, hx] for rva, hx in np462._SIGNATURES_462]
    assert len(sigs) == 102
    cases = [{"name": "clean", "mutation": None}]
    # Mutate first, middle, variable-width 60B (0xaac5a0), governance GetCost (0x4e6da0), and final signature bytes
    var_idx = next(i for i, (_, hx) in enumerate(np462._SIGNATURES_462) if len(hx) > 64)
    gov_idx = next(i for i, (rva, _) in enumerate(np462._SIGNATURES_462) if rva == 0x4E6DA0)
    for idx, label in [(0, "first"), (38, "middle"), (var_idx, "varlen-tail"), (gov_idx, "gov-cost"), (101, "last")]:
        rva, hx = np462._SIGNATURES_462[idx]
        byte_off = (len(hx) // 2 - 1) if label == "varlen-tail" else 0
        cases.append({
            "name": label,
            "mutation": [rva, byte_off, int(hx[byte_off * 2 : byte_off * 2 + 2], 16) ^ 0xFF],
        })

    results = _run_node({"mode": "guard", "source": rendered, "signatures": sigs, "cases": cases})
    clean = results[0]
    assert clean["error"] is None
    assert clean["hasExports"] is True
    assert "NativeFunction" in clean["ops"]

    for mutated in results[1:]:
        assert mutated["error"] == GUARD_ERROR, mutated
        assert mutated["hasExports"] is False
        assert mutated["ops"] == ["getModuleByName:stellaris.exe"]


@SKIP_NODE
def test_462_node_vm_fake_memory_deltas():
    rendered = native_builds.render_native_source(CORONA, PACKAGE_DIR)
    sigs = [[rva, hx] for rva, hx in np462._SIGNATURES_462]
    res = _run_node({"mode": "functional", "source": rendered, "signatures": sigs})

    assert res["techFound"] == {"found": True, "technology": "tech_lasers_1"}
    assert res["techMissing"] == {"found": False, "technology": "tech_lasers_2"}

    assert res["obs"]["status"] == "dump_requested"
    assert res["obsNoSaveMgr"]["status"] == "ambiguous"
    assert "save manager is unavailable" in res["obsNoSaveMgr"]["reason"]

    assert res["attached"]["status"] == "events_load_returned"
    assert len(res["loadFile"]) == 1
    lf = res["loadFile"][0]
    assert lf["mgrOffset"] == 0x330
    assert lf["filename"].startswith("qs_attach_events_") and lf["filename"].endswith(".txt")
    assert (lf["flag1"], lf["flag2"]) == (0, 1)

    assert res["convertEmptyNoSlotId"]["status"] == "submitted"
    assert res["convertOccWithSlotId"]["status"] == "submitted"
    assert res["convertMismatchSlotId"]["status"] == "ambiguous"
    assert "Exact district zone slot changed" in res["convertMismatchSlotId"]["reason"]
    assert res["upgradeBldg"]["status"] == "submitted"

    assert res["queueShip"]["status"] == "submitted"
    assert res["queueStarbaseMod"]["status"] == "submitted"

    assert res["eventOk"]["status"] == "submitted"
    assert res["eventOutOfBounds"]["status"] == "blocked"
    assert "outside the event options" in res["eventOutOfBounds"]["reason"]

    assert res["setPolicy"]["status"] == "submitted"
    assert res["activateEdict"]["status"] == "submitted"
    assert res["improveRelations"]["status"] == "submitted"
    assert res["declareWar"]["status"] == "submitted"

    # Verify exact native ABI writes inside dispatched structs
    assert res["calls"]["diploCreate"] == [0x2D7F]
    dispatched = res["calls"]["dispatched"]
    zone_slots = [d["zoneSlotWritten"] for d in dispatched if d["zoneSlotWritten"] is not None]
    assert zone_slots == [50, 51]
    assert any(d["envoyAssignment"] == 0 for d in dispatched)
    assert any(d["starbaseSlotWritten"] == 0 for d in dispatched)


@SKIP_NODE
def test_462_node_vm_governance_submit():
    rendered = native_builds.render_native_source(CORONA, PACKAGE_DIR)
    sigs = [[rva, hx] for rva, hx in np462._SIGNATURES_462]
    res = _run_node({"mode": "governance", "source": rendered, "signatures": sigs})

    assert res["tradAdoptOk"]["status"] == "submitted"
    assert res["tradActivateBadKind"]["status"] == "blocked"
    assert "ascension perk" in res["tradActivateBadKind"]["reason"]
    assert res["tradActivateOk"]["status"] == "submitted"
    assert res["perkBadKind"]["status"] == "blocked"
    assert "does not have perk kind" in res["perkBadKind"]["reason"]
    assert res["perkOk"]["status"] == "submitted"

    assert res["agendaInsufficientProgress"]["status"] == "blocked"
    assert "completion cost" in res["agendaInsufficientProgress"]["reason"]
    assert res["agendaEarlyOk"]["status"] == "submitted"
    assert res["agendaEarlyOk"]["early"] is True
    assert res["agendaNormalOk"]["status"] == "submitted"
    assert res["agendaNormalOk"]["early"] is False
    assert res["agendaNullSentinel"]["status"] == "blocked"
    assert res["setAgendaOk"]["status"] == "submitted"

    assert res["fcWrongOwner"]["status"] == "blocked"
    assert "country 0" in res["fcWrongOwner"]["reason"]
    assert res["fcCompleted"]["status"] == "blocked"
    assert "completed or closed" in res["fcCompleted"]["reason"]
    assert res["fcOk"]["status"] == "submitted"
    assert res["unassignOk"]["status"] == "submitted"

    assert res["traitNotInPool"]["status"] == "blocked"
    assert "candidate pools" in res["traitNotInPool"]["reason"]
    assert res["traitOk"]["status"] == "submitted"
    assert res["traitNoPendingPicks"]["status"] == "blocked"
    assert "no pending trait" in res["traitNoPendingPicks"]["reason"]

    assert res["invalidAgendaRejected"]["status"] == "blocked"
    assert res["idempFirst"]["status"] == "submitted"
    assert res["idempSecond"] == res["idempFirst"]
    assert "Operation token is bound to a different request" in res["idempConflictErr"]
    assert "Malformed typed governance request" in res["emptyTokenErr"]
    assert "Malformed typed governance request" in res["badCountryErr"]
    assert res["unpausedBlocked"]["status"] == "blocked"
    assert "paused" in res["unpausedBlocked"]["reason"]

    st = res["state"]
    assert st["getCostCalls"] == 2
    assert st["findTraitCalls"] == 2
    assert st["destroyed"] == [0x690DB0]
    dispatched = st["dispatched"]
    # Expected 9 dispatched commands: adopt, activate_trad, activate_perk, early_agenda,
    # finish_agenda, set_agenda, fc_assign, unassign, pick_trait, idempFirst
    assert len(dispatched) == 10
    assert dispatched[0] == {"vtable": 0x25333D8, "country": 0, "targetPtr": res["expectedAdoptPtr"]}
    assert dispatched[1] == {"vtable": 0x25333D8, "country": 0, "targetPtr": res["expectedTradPtr"]}
    assert dispatched[2] == {"vtable": 0x2533490, "country": 0, "targetPtr": res["expectedPerkPtr"]}
    assert dispatched[3] == {"vtable": 0x2588320, "country": 0}
    assert dispatched[4] == {"vtable": 0x2587E18, "country": 0}
    assert dispatched[5] == {"vtable": 0x2587970, "country": 0, "agenda": "agenda_infinite_creation"}
    assert dispatched[6] == {
        "vtable": 0x25C0F40, "envoy": 2, "locType": 8, "assignment": 5, "target": 3, "position": 0, "flag": 1,
    }
    assert dispatched[7] == {
        "vtable": 0x25C0F40, "envoy": 2, "locType": 0, "assignment": 10, "target": 0xFFFFFFFF,
        "position": 0, "flag": 1,
    }
    assert dispatched[8] == {
        "vtable": 0x25C1168, "leader": 2, "country": 0, "trait": "trait_leader_offered",
    }


def test_scan_native_profile_on_synthetic_pe(tmp_path: Path):
    sys.path.insert(0, str(SCRIPTS_DIR))
    try:
        import scan_native_profile
    finally:
        sys.path.pop(0)

    # Construct minimal valid PE with one .text section starting at RVA 0x1000, raw 0x200
    pe_offset = 0x80
    buf = bytearray(0x600)
    buf[0:2] = b"MZ"
    struct.pack_into("<I", buf, 0x3C, pe_offset)
    buf[pe_offset : pe_offset + 4] = b"PE\x00\x00"
    struct.pack_into("<H", buf, pe_offset + 6, 1)  # NumberOfSections
    struct.pack_into("<H", buf, pe_offset + 20, 0x10)  # SizeOfOptionalHeader
    sec_off = pe_offset + 24 + 0x10
    buf[sec_off : sec_off + 8] = b".text\x00\x00\x00"
    struct.pack_into("<4I", buf, sec_off + 8, 0x400, 0x1000, 0x400, 0x200)

    exe = tmp_path / "fake.exe"
    exe.write_bytes(bytes(buf))
    report = scan_native_profile.scan_executable(exe)
    assert report["matched"] == 0
    assert report["total"] == 102
    assert report["build"] is None
    assert scan_native_profile.main([str(exe)]) == 0
    assert scan_native_profile.main([str(exe), "--require-462"]) == 1
