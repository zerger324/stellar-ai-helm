"""Corona Borealis v4.6.2 (9281) native profile translation and live-code guards."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
import re

CORONA_BOREALIS_462_SHA256 = "acacab222b23eac42b350ce6f0eb951b036cde3c6f282625dee33b2b3e710f38"

# Newly introduced 4.6.2 RVAs embedded directly by profile transforms (not present in 4.5.2):
# - 0x5295d0: CEventManager::LoadFile wrapper target (via vbtable thunk 0x52e070)
# - 0x335a128: CZoneSlot pool root (CDistrict -> CZoneSlot -> CZone indirection)
_EXTRA_462_RVAS = frozenset({0x5295d0, 0x335a128})
_GOVERNANCE_462_RVAS = frozenset(
    {
        # 24 new 4.6.2 governance code RVAs
        0x1CAF90,
        0x1CAFD0,
        0x25B2F0,
        0x25B340,
        0x4E6DA0,
        0x558B20,
        0x690DB0,
        0x78C840,
        0x78CD70,
        0x78CE00,
        0x78D440,
        0x790150,
        0x790260,
        0x792500,
        0x796A20,
        0x796A90,
        0x796C30,
        0x796CA0,
        0x7A1850,
        0x7A18A0,
        0x7A1CD0,
        0xD02DD0,
        0x1ED65D0,
        0x1ED6AB0,
        # 6 new .rdata command vtable RVAs
        0x25333D8,
        0x2533490,
        0x2587970,
        0x2587E18,
        0x2588320,
        0x25C1168,
        # 6 new .data database / pool / sentinel RVAs
        0x33573E8,
        0x3357708,
        0x3357710,
        0x33579E8,
        0x3358230,
        0x335A108,
    }
)
_ALLOWED_LARGE_HEX = frozenset({0xFFFFFF, 0x1000000, 0x7FFFFFFF, 0xFFFFFFFF}) | _EXTRA_462_RVAS

_JS_TOKEN = re.compile(
    r"/\*.*?\*/|//[^\n]*|'(?:\\.|[^'\\])*'|\"(?:\\.|[^\"\\])*\"|0x[0-9a-fA-F]+",
    re.DOTALL,
)

_RVA_462: dict[int, int] = {
    0x15bcf0: 0x1742f0,
    0x15be90: 0x174470,
    0x160ff0: 0x1797c0,
    0x1ae1f0: 0x1c9600,
    0x227dc0: 0x298090,
    0x227ef0: 0x2981c0,
    0x24c580: 0x2e8bd0,
    0x435ab0: 0x46e5a0,
    0x597aa0: 0x605d60,
    0x5f88a0: 0x690730,
    0x6b2ca0: 0x781640,
    0x6b2cd0: 0x781670,
    0x6b34c0: 0x781ec0,
    0x6b6620: 0x784fb0,
    0x6b94e0: 0x787f10,
    0x6b9820: 0x788250,
    0x6baa80: 0x789530,
    0x6bacf0: 0x7897a0,
    0x6baf60: 0x789a10,
    0x6bb1d0: 0x789c80,
    0x6bb4f0: 0x78a0e0,
    0x6c0330: 0x78f900,
    0x6c0890: 0x78fe80,
    0x6c0eb0: 0x7904c0,
    0x6c7740: 0x796cf0,
    0x6c7970: 0x796f20,
    0x6c7a70: 0x797020,
    0x6c8d70: 0x798320,
    0x6d1b90: 0x7a1580,
    0x6d21f0: 0x7a1bf0,
    0x6d2260: 0x7a1c60,
    0x6d2330: 0x7a1d30,
    0x6d29d0: 0x7a23d0,
    0x6d2b40: 0x7a2540,
    0x8cb340: 0x9e3720,
    0x8cb860: 0x9e3c40,
    0x940120: 0xa4fde0,
    0x940140: 0xa4fe00,
    0x961930: 0xa71d20,
    0x99bfb0: 0xaac5a0,
    0x99cd60: 0xaad360,
    0x9a9860: 0xad1a40,
    0x9addf0: 0xad5fd0,
    0x9adf10: 0xad60f0,
    0x9d5e90: 0xaffbf0,
    0x9d8280: 0xb01f50,
    0xa590c0: 0xb55530,
    0xa5a430: 0xb567f0,
    0xa5b9a0: 0xb58610,
    0xa61f40: 0xb5ebb0,
    0xa68790: 0xb65720,
    0xa689f0: 0xb65980,
    0xa70830: 0xb6d930,
    0xa708a0: 0xb6d9a0,
    0xa709b0: 0xb6db10,
    0xa70c40: 0xb6dda0,
    0xa71210: 0xb6e370,
    0xacb850: 0xbdc3b0,
    0xacc060: 0xbdcbc0,
    0xacc290: 0xbdcdf0,
    0xacc700: 0xbdd260,
    0xacd7d0: 0xbde330,
    0xacd820: 0xbde380,
    0xacd870: 0xbde3d0,
    0xacd910: 0xbde470,
    0xb0e680: 0xc1fe70,
    0xbe92f0: 0xd02b10,
    0xccd000: 0xdeb860,
    0xcd32b0: 0xdf19c0,
    0xe2f4c0: 0xf5e5f0,
    0xeba020: 0xfeb3d0,
    0xebc230: 0xfed5d0,
    0x1b69180: 0x1d2cd10,
    0x1d0dbe0: 0x1ed59f0,
    0x1d0dc50: 0x1ed5a60,
    0x2021868: 0x21ecda0,
    0x20218ac: 0x21ecde4,
    0x22fe610: 0x24e8370,
    0x23374d0: 0x2528568,
    0x2337510: 0x25285e0,
    0x23436f0: 0x2532ee8,
    0x2343850: 0x2532e38,
    0x2376900: 0x2560d50,
    0x23914e8: 0x2584b50,
    0x2391880: 0x2585618,
    0x2391f80: 0x2585990,
    0x2392190: 0x2585780,
    0x2392e18: 0x25865d0,
    0x2393770: 0x2586e70,
    0x239e0a0: 0x25922c8,
    0x23abdd8: 0x25a12b0,
    0x23ae6d0: 0x25a5ba0,
    0x23ae878: 0x25a5ef0,
    0x23aea20: 0x25a6098,
    0x23aebc8: 0x25a6738,
    0x23aed70: 0x25a6590,
    0x23aef18: 0x25a4908,
    0x23af0c0: 0x25a6240,
    0x23af780: 0x25a8a00,
    0x23afe20: 0x25a90a0,
    0x23b0170: 0x25a8d50,
    0x23b04c0: 0x25a9740,
    0x23b2438: 0x25aad00,
    0x23b25e0: 0x25aab20,
    0x23b4138: 0x25ab810,
    0x23b9008: 0x25af2d8,
    0x23c1b60: 0x25b7800,
    0x23c1ef8: 0x25b7b98,
    0x23c47e0: 0x25ba7f0,
    0x23cae08: 0x25c0f40,
    0x3112358: 0x3357428,
    0x3112360: 0x3357430,
    0x3112400: 0x33574e8,
    0x3112558: 0x3357678,
    0x3112598: 0x33576c0,
    0x3112648: 0x3357778,
    0x3112808: 0x33573e0,
    0x3112838: 0x33579b0,
    0x3112840: 0x33579a8,
    0x3112848: 0x33579c8,
    0x3112850: 0x33579c0,
    0x3112858: 0x33579b8,
    0x3112860: 0x33579e0,
    0x3112868: 0x33579d8,
    0x3112870: 0x33579d0,
    0x31128e0: 0x3357a48,
    0x3112900: 0x3357aa8,
    0x3112910: 0x3357ac0,
    0x31129d8: 0x3357ba0,
    0x31136b0: 0x3358978,
    0x31138b0: 0x3358b90,
    0x3113d20: 0x3359000,
    0x3113d28: 0x3359008,
    0x3114670: 0x3359b10,
    0x31146e0: 0x3357800,
    0x3114700: 0x3359b98,
    0x3114b90: 0x335a148,
    0x3114ba0: 0x335a118,
    0x3114c38: 0x335a1e8,
    0x3114c40: 0x335a1e0,
    0x3114c58: 0x335a1c8,
    0x3114c60: 0x335a1f8,
    0x3114cd8: 0x335a278,
    0x3114ce0: 0x335a270,
    0x3114d10: 0x335a280,
    0x3114d18: 0x335a350,
    0x3114e08: 0x335a358,
    0x3114e10: 0x335a360,
    0x3114e28: 0x335a388,
    0x3114e30: 0x335a398,
    0x3114e68: 0x335a3d8,
    0x3152ca8: 0x3357af8,
}

_SIGNATURES_462: tuple[tuple[int, str], ...] = (
    (0x1742f0, "48895c241048896c2418565741574883ec20488b6928498bf04c8bfa488bd94c"),
    (0x174470, "40534883ec204883792810488bd9720e8339017409488b4910e88288bb01c643"),
    (0x1797c0, "40534883ec204883793010488bd9720f837908017409488b4918e83135bb01c6"),
    (0x1c9600, "b001c3cccccccccccccccccccccccccc4883ec28488bd1488d0d727d3502e83d"),
    (0x1caf90, "40534883ec20488d05139f3602488bd9488901f6c201740aba30000000e82a1e"),
    (0x1cafd0, "40534883ec20488d05d39e3602488bd9488901f6c201740aba28000000e8ea1d"),
    (0x25b2f0, "4883ec28b930000000e8a21af90133d24889442430488d0dcc802d02c74008ff"),
    (0x25b340, "4883ec28b930000000e8521af90133d24889442430488d0d34812d02c74008ff"),
    (0x298090, "4883ec28b920000000e8024df501488b0d630f0c03488944243048c7442430ff"),
    (0x2981c0, "4883ec28b920000000e8d24bf501488b0d2b0e0c03488944243048c7442430ff"),
    (0x2e8bd0, "48895c2408574883ec20488bf933db488b0dea1707034885c9740f488b894001"),
    (0x46e5a0, "4883ec38b928000000e8f2e7d701488b0ddba5ee02488bd04889442440488b05"),
    (0x4e6da0, "48895c242048894c24085556574154415541564157488dac2410feffff4881ecf00200004d8b"),
    (0x5295d0, "48895c2410488974241848897c242055488dac24a0fbffff4881ec6005000041"),
    (0x558b20, "4889542410534883ec504c8b89a80000004c8bc1498bd94180790400750f6690"),
    (0x605d60, "48895c2408574883ec20488d05ff25ee01c741340000000048894120488bd948"),
    (0x690730, "48895c240848896c24104889742418574883ec300fb6ea488bf9488d05f7503a"),
    (0x690db0, "48895c2408574883ec2048837948108bfa488bd9720f837920017409488b4930e83bbf69"),
    (0x781640, "40534883ec20488d056338db01488bd9488901f6c201740aba38000000e87ab7"),
    (0x781670, "40555356574154415541564157488dac2498fdffff4881ec68030000488bf148"),
    (0x781ec0, "4055574154415641574881ecc0030000488d6c242048899dd80300004889b5e8"),
    (0x784fb0, "4889742410574883ec20488b15c753bd02488bf14885d2742a448b4120418bc0"),
    (0x787f10, "4883ec28b938000000e8824ea601488bc8488944243033d2c74008ffffffff89"),
    (0x788250, "4883ec28b930000000e8424ba60133d24889442430488d0de4c8df01c74008ff"),
    (0x789530, "4883ec38b920000000e86238a601488b0d1be8bc0248c7442420fffffffff20f"),
    (0x7897a0, "4883ec28b918000000e8f235a601488b0d73e4bc02488944243048894808488d"),
    (0x789a10, "4883ec38b920000000e88233a601488b0dbbe1bc0248c7442420fffffffff20f"),
    (0x789c80, "4883ec38b920000000e81231a601488bd04889442440488b0533f6bc02b9ffff"),
    (0x78a0e0, "4883ec284c8b05fd00bd024c8bd24c8bc94d85c074288b51208bc225ffffff00"),
    (
        0x78c840,
        "48895c2408488974241048897c24185541544155415641"
        "57488dac2420ffffff4881ece0010000488bf1488b1577",
    ),
    (0x78cd70, "40534883ec20488b156bd4bc024885d2742a448b4120418bc025ffffff003b42"),
    (0x78ce00, "48895c2408488974241048897c2418554154415541564157488dac2400ffffff4881ec00020000488bf1"),
    (0x78d440, "48895c240848897424205557415441564157488dac2460ffffff4881eca00100004c"),
    (0x78f900, "488954241055565741544155415641574881ecd0010000488d6c242048899df00100004c"),
    (0x78fe80, "48895c240848895424105556574154415541564157488d6c24f04881ec100100004c8bf1"),
    (0x790150, "405341554883ec3848896c24504c8be94889742458488b350477bc0248897c24"),
    (0x790260, "48895c240848896c2418488974242048895424105741544155415641574881ec9001"),
    (0x7904c0, "48895c2408574883ec20488b15179dbc02488bf94885d2742a448b4130418bc0"),
    (0x792500, "48895c2408574883ec2048837950108bfa488bd9720f837928017409488b4938e8eb"),
    (0x796a20, "4883ec284c8b05bd37bc024c8bd24c8b59284d85c0742b448b4920418bc125ff"),
    (0x796a90, "40554883ec60488d6c242048895d5048897d58488bf9488b153b37bc024885d2"),
    (0x796c30, "4883ec284c8b51284c8bda4d85d274574c8b05a135bc024d85c0742b448b4920"),
    (0x796ca0, "488b154135bc024c8bc94885d2742a448b4120418bc025ffffff003b42207319"),
    (0x796cf0, "40534883ec20488d05b3e1d901488bd9488901f6c201740abaf8000000e8ca60"),
    (0x796f20, "48895c2408574883ec20488b15b732bc02488bf94885d2742a448b4120418bc0"),
    (0x797020, "48895c241048897424185557415441564157488d6c24c94881ec00010000488b"),
    (0x798320, "4c8bc2b201e9d6020000cccccccccccc40554881ec80000000488d6c24304889"),
    (0x7a1580, "4883ec28b930000000e812b8a401488bc8488944243033d2c74008ffffffff89"),
    (0x7a1850, "4883ec28b928000000e842b5a40133d24889442430488d0dac65de01c74008ff"),
    (0x7a18a0, "4883ec28b928000000e8f2b4a40133d24889442430488d0d646ade01c74008ff"),
    (0x7a1bf0, "4883ec28b958000000e8a2b1a4014889442430c74008ffffffff33d289500cc7"),
    (0x7a1c60, "4883ec28b958000000e832b1a4014889442430c74008ffffffff33d289500cc7"),
    (0x7a1cd0, "4883ec28b958000000e8c2b0a4014889442430c74008ffffffff33d289500cc7"),
    (0x7a1d30, "4883ec28b938000000e862b0a401488bc8488944243033d2c74008ffffffff89"),
    (0x7a23d0, "40534883ec20b9f8000000e8c0a9a40133c94889442430488bd889480c668948"),
    (0x7a2540, "4883ec28b930000000e852a8a40133d24889442430488d0d7440de01c74008ff"),
    (0x9e3720, "48895c24185556574881ec60050000b948050000e867968001488bf848898424"),
    (0x9e3c40, "40534881ec70050000b960050000e84d918001488bd848898424800500000f57"),
    (0xa4fde0, "4885d2488d422041b808000000490f44c08b00894120c3cccccccccccccccccc"),
    (0xa4fe00, "4885d2488d422041b808000000490f44c08b00894124c3cccccccccccccccccc"),
    (0xa71d20, "4883ec28b958000000e872b077014889442430c74008ffffffff33d289500cc7"),
    (
        0xaac5a0,
        "48895c2410488974241848894c2408574883ec20498bf8488bf1c74108ff"
        "ffffff33c9894e0cc746100000ffff66894e14884e16894e18488d05d24c",
    ),
    (0xaad360, "48895c2408574883ec30448b4120b889b5f81441f7e84533d2488bd9c1fa0d8b"),
    (0xad1a40, "48895c240848897c242055488bec4883ec40488b1dbf66880281f9243c00000f"),
    (0xad5fd0, "48896c2410574885d2488d4220488b159c428802bd08000000480f44c54c8bd9"),
    (0xad60f0, "48895c240848897424104885d2488d4220488b1578418802be08000000480f44"),
    (0xaffbf0, "4883ec28488b49204885c97416488b014c8bc233d2ff505884c07407b0014883"),
    (0xb01f50, "4883ec28b928000000e842ae6e0133d24889442430488d0da498aa01c74008ff"),
    (0xb55530, "4055565741544155415641574881ec90010000488d6c243048899da001000048"),
    (0xb567f0, "48895c2408488974241048897c24184c8974242055488d6c24d04881ec30010000488bf2488bf94c"),
    (0xb58610, "48895c240848895424105556574154415541564157488d6c24d94881ec900000004c"),
    (0xb5ebb0, "40534883ec20488b15e38f7f024885d2742a448b4120418bc025ffffff003b42"),
    (0xb65720, "488b15e9437f024885d2742a448b4138418bc025ffffff003b422073198bc848"),
    (0xb65980, "48895c2408488974241048897c2418554154415541564157488bec4883ec500f297424404c8bc148"),
    (0xb6d930, "4883ec28b940000000e862f4670133d24889442430488d0dc428a40148890848"),
    (0xb6d9a0, "4883ec28b988000000e8f2f36701488bc84889442430c74008ffffffff4533c0"),
    (0xb6db10, "4883ec28b940000000e882f2670133d24889442430488d0dc429a40148890848"),
    (0xb6dda0, "4883ec28b928000000e8f2ef670133d24889442430488d0dbc20a401c74008ff"),
    (0xb6e370, "4883ec28b940000000e822ea670133d24889442430488d0d4c0fa40148890848"),
    (0xbdc3b0, "40554883ec60488d6c242048895d5048897d58488bda488b050bb777024c6348"),
    (0xbdcbc0, "48895c24084889742410574883ec204c8b0512d67702488bf2488bf9b3014d85"),
    (0xbdcdf0, "48895c240848896c24104889742418574883ec70488bfa488be940b601488b15d4d3"),
    (0xbdd260, "48895c240848896c24104889742418574883ec70488bfa488be940b601488b1564cf"),
    (0xbde330, "4883ec28b930000000e862ea600133d24889442430488d0db4949d01c74008ff"),
    (0xbde380, "4883ec28b928000000e812ea600133d24889442430488d0dfc979d01c74008ff"),
    (0xbde3d0, "4883ec28b928000000e8c2e9600133d24889442430488d0df4969d01c74008ff"),
    (0xbde470, "4883ec28b928000000e822e9600133d24889442430488d0de4949d01c74008ff"),
    (0xc1fe70, "48895c242055488dac2470fbffff4881ec90050000b978050000e811cf5c0148"),
    (0xd02b10, "4883ec28b938000000e882a24e0133d24889442430488d0d14e48b01c74008ff"),
    (0xd02dd0, "4883ec28b958000000e8c29f4e014889442430c74008ffffffff33d289500cc7"),
    (0xdeb860, "4883ec28488bc148c1e820480fbec04883c0010f84a30000004883f801744b48"),
    (0xdf19c0, "4c8b0d498156024c8bc1899130050000c78134050000ffffffff4d85c974258b"),
    (0xf5e5f0, "40534883ec20440fb64204488bd94183e8010f84450100004183e8010f84a200"),
    (0xfeb3d0, "48894c2408555356574154415541564157488dac2478faffff4881ec88060000488b"),
    (0xfed5d0, "48895c240848897c241055488d6c24a94881ecc0000000488bd933ff897db740"),
    (0x1d2cd10, "e9efed4c00cccccccccccccccccccccc48895c2408574883ec200f57c0488bd9"),
    (0x1ed59f0, "4883ec38488b155d4948014c8d5124440fb659344885d2742a448b4120418bc0"),
    (0x1ed5a60, "48895c241048896c2418574883ec204c8b05e2484801488bea488bf94d85c074"),
    (0x1ed65d0, "40564883ec30488b157b3d480148895c24404c897424284c8bf14c897c242048"),
    (0x1ed6ab0, "48895c24084889742410574883ec20488bd9488d5128488b0d1b0f4801e84e20"),
    (0x21ecda0, "40534883ec20488bd9eb0f488bcbe8d914030085c07413488bcbe8b544010048"),
    (0x21ecde4, "e9b7ffffffcccccc488bc44c8948204c8940184889501053565741564883ec38"),
)

_DIPLO_TOKENS_462: tuple[tuple[int, int, str], ...] = (
    (0x2a2d, 0x2a4e, "propose_research_agreement"),
    (0x2d52, 0x2d7f, "declare_war"),
    (0x2d53, 0x2d80, "offer_peace"),
    (0x3383, 0x33ba, "propose_embassy"),
    (0x3384, 0x33bb, "make_rival"),
    (0x3385, 0x33bc, "insult"),
    (0x3524, 0x355b, "end_rivalry"),
    (0x3525, 0x355c, "recall_embassy"),
    (0x3695, 0x36cd, "close_borders"),
    (0x3696, 0x36ce, "open_borders"),
    (0x3cb4, 0x3cfb, "propose_commercial_pact"),
    (0x40da, 0x4125, "propose_non_aggression_pact"),
    (0x40ef, 0x413a, "propose_migration_pact"),
)

_LOAD_ATTACHED_OLD = """function loadAttachedEvents(token) {
    if (pauseState().paused !== true) throw new NativePreconditionError('Pause before loading the attached bridge');
    const manager = base.add(0x3152ca8).readPointer();
    if (manager.isNull()) throw new NativePreconditionError('Event manager unavailable');
    const filename = 'qs_attach_events_' + token + '.txt';
    const text = Memory.alloc(0x30);
    text.writeByteArray(new Uint8Array(0x30));
    text.add(0x28).writeU64(15);
    assignString(text, Memory.allocUtf8String(filename), filename.length);
    try {
        const loadFile = new NativeFunction(base.add(0x3f3c50), 'void', ['pointer','pointer','uint8'], 'win64');
        loadFile(manager, text, 0);
    } finally { cleanString(text); }
}"""

# Verified statically on stellaris.exe 4.6.2 (0x9bad40 -> 0x9baf20 -> call [rax+8] -> 0x52e070 -> 0x5295d0):
# CEventManager primary subobject lies at +0x330; rdx is NUL-terminated char*; r8b=0 (allow), r9b=1 (reloadable).
_LOAD_ATTACHED_NEW = """function loadAttachedEvents(token) {
    if (pauseState().paused !== true) throw new NativePreconditionError('Pause before loading the attached bridge');
    const manager = base.add(0x3152ca8).readPointer();
    if (manager.isNull()) throw new NativePreconditionError('Event manager unavailable');
    const filename = 'qs_attach_events_' + token + '.txt';
    const loadFile = new NativeFunction(base.add(0x5295d0), 'void', ['pointer', 'pointer', 'uint8', 'uint8'], 'win64');
    loadFile(manager.add(0x330), Memory.allocUtf8String(filename), 0, 1);
}"""

_PLANET_EXACT_OLD = """function planetExactReferences(request, colony) {
    const districts = planetHandleArray(colony, 0x88, 0x94, 128, 'Colony district');
    if (!districts.includes(Number(request.district_id))) throw new Error('District no longer belongs to this colony');
    const district = planetPoolObject(0x3114cd8, request.district_id, 8, 'District');
    const zones = planetHandleArray(district, 0x30, 0x3c, 32, 'District zone', true);
    const occupant = zones[request.slot_index];
    if (occupant === undefined) throw new Error('Exact district slot changed');
    if (request.kind === 'convert_zone' && occupant === 4294967295) {
        if (Object.hasOwn(request, 'zone_id') || Object.hasOwn(request, 'source_zone')) {
            throw new Error('Empty district slot cannot carry a source zone');
        }
        return;
    }
    if (occupant !== Number(request.zone_id)) throw new Error('Exact district slot changed');
    const zone = planetPoolObject(0x3114d18, request.zone_id, 8, 'Zone');
    // Native ZoneType::CanBuild at 0x480190..0x4801ae resolves this same
    // slot via 0x482700, then compares Zone+0x20 with the requested type.
    const sourceType = zone.add(0x20).readPointer();
    if (sourceType.isNull() || keyAt(sourceType, 0x20, 0x30, 0x38) !== request.source_zone) {
        throw new Error('Source zone type changed');
    }
    if (request.kind === 'convert_zone') return;
    // Zone serializer 0x78e230 receives the secondary interface at full+0x10.
    // Its buildings vector at interface+0x190 is full+0x1a0; the native U32
    // vector serializer 0x2a8890 reads pointer+8/count+0x14, stride 4.
    const buildings = planetHandleArray(zone, 0x1a8, 0x1b4, 256, 'Zone building');
    if (!buildings.includes(Number(request.building_id))) throw new Error('Building no longer belongs to this exact zone');
    const building = planetPoolObject(0x3114ce0, request.building_id, 8, 'Building');
    const type = building.add(0x20).readPointer();
    if (type.isNull() || keyAt(type, 0x20, 0x30, 0x38) !== request.source_building ||
        type.add(0x1a68).readS32() !== 0) throw new Error('Source ordinary building type changed');
}"""

_PLANET_EXACT_NEW = """function planetExactReferences(request, colony) {
    const districts = planetHandleArray(colony, 0x88, 0x94, 128, 'Colony district');
    if (!districts.includes(Number(request.district_id))) throw new Error('District no longer belongs to this colony');
    const district = planetPoolObject(0x3114cd8, request.district_id, 8, 'District');
    const zoneSlots = planetHandleArray(district, 0x30, 0x3c, 32, 'District zone slot', true);
    const slotHandle = zoneSlots[request.slot_index];
    if (slotHandle === undefined || slotHandle === 4294967295) throw new Error('Exact district slot changed');
    if (Object.hasOwn(request, 'zone_slot_id') && Number(request.zone_slot_id) !== slotHandle) {
        throw new Error('Exact district zone slot changed');
    }
    const slotObj = planetPoolObject(0x335a128, String(slotHandle), 0x10, 'Zone slot');
    const occupant = slotObj.add(0x20).readU32();
    if (request.kind === 'convert_zone' && occupant === 4294967295) {
        if (Object.hasOwn(request, 'zone_id') || Object.hasOwn(request, 'source_zone')) {
            throw new Error('Empty district slot cannot carry a source zone');
        }
        return slotHandle;
    }
    if (occupant !== Number(request.zone_id)) throw new Error('Exact district slot changed');
    const zone = planetPoolObject(0x3114d18, request.zone_id, 8, 'Zone');
    const sourceType = zone.add(0x20).readPointer();
    if (sourceType.isNull() || keyAt(sourceType, 0x20, 0x30, 0x38) !== request.source_zone) {
        throw new Error('Source zone type changed');
    }
    if (request.kind === 'convert_zone') return slotHandle;
    const buildings = planetHandleArray(zone, 0x1a8, 0x1b4, 256, 'Zone building');
    if (!buildings.includes(Number(request.building_id))) throw new Error('Building no longer belongs to this exact zone');
    const building = planetPoolObject(0x3114ce0, request.building_id, 8, 'Building');
    const type = building.add(0x20).readPointer();
    if (type.isNull() || keyAt(type, 0x20, 0x30, 0x38) !== request.source_building ||
        type.add(0x1a68).readS32() !== 0) throw new Error('Source ordinary building type changed');
    return slotHandle;
}"""

_PLANET_CALLSITE_OLD = """    if (request.kind === 'cancel_construction') {
        const item = planetPoolObject(0x3114b90, request.item_id, 8, 'Construction item');
        if (item.add(0x20).readU32() !== Number(request.queue_id) || item.add(0x24).readU32() !== 0) {
            throw new Error('Exact paid item changed queue or payer');
        }
    } else {
        planetExactReferences(request, colony);
    }"""

_PLANET_CALLSITE_NEW = """    let slotHandle = null;
    if (request.kind === 'cancel_construction') {
        const item = planetPoolObject(0x3114b90, request.item_id, 8, 'Construction item');
        if (item.add(0x20).readU32() !== Number(request.queue_id) || item.add(0x24).readU32() !== 0) {
            throw new Error('Exact paid item changed queue or payer');
        }
    } else {
        slotHandle = planetExactReferences(request, colony);
    }"""

_PLANET_META_OLD = """        return {command, validate: validator, meta: {normal_command: request.kind,
            planet_id: request.planet_id, colony_id: request.colony_id, queue_id: request.queue_id}};"""

_PLANET_META_NEW = """        return {command, validate: validator, meta: {normal_command: request.kind,
            planet_id: request.planet_id, colony_id: request.colony_id, queue_id: request.queue_id,
            ...(slotHandle !== null ? {native_zone_slot_handle: slotHandle} : {})}};"""


def _replace_exact(text: str, old: str, new: str, expected_count: int, label: str) -> str:
    actual = text.count(old)
    if actual != expected_count:
        raise ValueError(f"4.6.2 transform mismatch for {label}: expected {expected_count}, found {actual}")
    return text.replace(old, new)


def _apply_462_transforms(source: str) -> str:
    text = _replace_exact(source, "state.add(0xf90)", "state.add(0x1080)", 3, "GameSession.save_manager")
    text = _replace_exact(text, "database.add(0x68).readPointer()", "database.add(0x70).readPointer()", 1, "CTech.ptr")
    text = _replace_exact(text, "database.add(0x74).readU32()", "database.add(0x7c).readU32()", 1, "CTech.count")
    text = _replace_exact(text, "database.add(0x78).readU8()", "database.add(0x80).readU8()", 1, "CTech.stride")

    text = _replace_exact(text, "database.add(0x50).readPointer()", "database.add(0x58).readPointer()", 8, "FlatDB.ptr")
    text = _replace_exact(text, "database.add(0x5c).readU32()", "database.add(0x64).readU32()", 8, "FlatDB.count")

    text = _replace_exact(text, ".add(0x1940).readS32()", ".add(0x1a68).readS32()", 2, "CBuildingType.position_type")
    text = _replace_exact(text, "planet.add(0xf7c).readS8()", "planet.add(0x10fc).readS8()", 1, "CColony.carrier_flag")
    text = _replace_exact(text, "planet.add(0xf78)", "planet.add(0x10f8)", 2, "CColony.carrier_queue")

    # Note: CStarbase.build_queue (+0x880) and CStarbase.shipyard_build_queue (+0x884)
    # are unchanged in 4.6.2 (in CStarbase::Write @ 0x8b16b0, r13 = this + 0x10, so
    # r13+0x870 = this+0x880 and r13+0x874 = this+0x884; verified live on Corona Borealis v4.6.2).

    text = _replace_exact(
        text,
        "    const optional = request.kind === 'convert_zone' ? ['zone_id', 'source_zone'] : [];",
        "    const optional = request.kind === 'convert_zone' ? ['zone_id', 'source_zone', 'zone_slot_id'] :\n"
        "        (['upgrade_building', 'demolish_building'].includes(request.kind) ? ['zone_slot_id'] : []);",
        1,
        "canonicalPlanetRequest.optional",
    )
    text = _replace_exact(
        text,
        "        'district', 'district_id', 'slot_index', 'source_zone', 'target_zone', 'zone_id',",
        "        'district', 'district_id', 'slot_index', 'zone_slot_id', 'source_zone', 'target_zone', 'zone_id',",
        1,
        "qsAvailabilityIdentity.zone_slot_id",
    )
    text = _replace_exact(text, _PLANET_EXACT_OLD, _PLANET_EXACT_NEW, 1, "planetExactReferences")
    text = _replace_exact(text, _PLANET_CALLSITE_OLD, _PLANET_CALLSITE_NEW, 1, "preparePlanetCommand.slotHandle")
    text = _replace_exact(
        text,
        "            if (conversion) orphan.add(0x18).writeS32(request.slot_index);",
        "            if (conversion) orphan.add(0x18).writeU32(slotHandle);",
        1,
        "buildable_zone.slot_handle",
    )
    text = _replace_exact(text, _PLANET_META_OLD, _PLANET_META_NEW, 1, "preparePlanetCommand.meta")

    text = _replace_exact(text, _LOAD_ATTACHED_OLD, _LOAD_ATTACHED_NEW, 1, "loadAttachedEvents")
    text = _replace_exact(text, "event.add(0x5f4).readS32()", "event.add(0x634).readS32()", 1, "CEvent.options_count")

    text = _replace_exact(text, "group.add(0x2e8).readPointer()", "group.add(0x320).readPointer()", 1, "CPolicyGroup.ptr")
    text = _replace_exact(text, "group.add(0x2f4).readS32()", "group.add(0x32c).readS32()", 1, "CPolicyGroup.count")
    text = _replace_exact(
        text,
        "qsCountryEntries(country, 0x1bb8, 0x1bc4, 8, group)",
        "qsCountryEntries(country, 0x2038, 0x2044, 8, group)",
        1,
        "CCountry.policies",
    )
    text = _replace_exact(
        text,
        "qsCountryEntries(country, 0x27f8, 0x2804, 0x10, edict)",
        "qsCountryEntries(country, 0x2cb8, 0x2cc4, 0x10, edict)",
        1,
        "CCountry.edicts",
    )
    text = _replace_exact(
        text,
        "country.add(0x2ab0).readPointer()",
        "country.add(0x2f70).readPointer()",
        1,
        "CCountry.species_rights",
    )
    text = _replace_exact(
        text,
        "command.add(0x28).readU32() !== 9",
        "command.add(0x28).readU32() !== 10",
        1,
        "assign_leader_command.default",
    )

    for old_tok, new_tok, name in _DIPLO_TOKENS_462:
        if name in ("declare_war", "offer_peace"):
            text = _replace_exact(
                text,
                f"qsCreateDiploAction(0x{old_tok:x})",
                f"qsCreateDiploAction(0x{new_tok:x})",
                1,
                f"war.{name}.create",
            )
            text = _replace_exact(
                text,
                f"qsWrapDiploAction(action, sender, receiver, 0x{old_tok:x})",
                f"qsWrapDiploAction(action, sender, receiver, 0x{new_tok:x})",
                1,
                f"war.{name}.wrap",
            )
        else:
            text = _replace_exact(
                text,
                f"token: 0x{old_tok:x},",
                f"token: 0x{new_tok:x},",
                1,
                f"diplo.{name}.token",
            )
    return text


def _translate_462_rvas(source: str) -> str:
    seen: set[int] = set()
    seen_extra: set[int] = set()

    def replace(match: re.Match[str]) -> str:
        token = match.group(0)
        if not token.startswith(("0x", "0X")):
            return token
        val = int(token, 16)
        mapped = _RVA_462.get(val)
        if mapped is not None:
            seen.add(val)
            return f"0x{mapped:x}"
        if val in _EXTRA_462_RVAS:
            seen_extra.add(val)
            return token
        if val > 0x150000 and val not in _ALLOWED_LARGE_HEX:
            raise ValueError(f"Unmapped 4.6.2 RVA token in JS code: {token}")
        return token

    translated = _JS_TOKEN.sub(replace, source)
    if seen != set(_RVA_462):
        missing = sorted(hex(x) for x in set(_RVA_462) - seen)
        raise ValueError(f"Native 4.6.2 source address inventory changed; missing: {missing}")
    if seen_extra != _EXTRA_462_RVAS:
        missing = sorted(hex(x) for x in _EXTRA_462_RVAS - seen_extra)
        raise ValueError(f"Native 4.6.2 new RVA inventory changed; missing: {missing}")
    return translated


def _signature_guard_462() -> str:
    entries = ", ".join(f'[0x{rva:x}, "{hx}"]' for rva, hx in _SIGNATURES_462)
    return "\n".join(
        [
            "'use strict';",
            "/* Reviewed 4.6.2 profile for Corona Borealis v4.6.2 (9281). */",
            "{ const module = Process.getModuleByName('stellaris.exe');",
            f"for (const [rva, expected] of [{entries}]) {{",
            "  const bytes = new Uint8Array(module.base.add(rva).readByteArray(expected.length / 2));",
            "  const actual = Array.from(bytes, b => b.toString(16).padStart(2, '0')).join('');",
            "  if (actual !== expected) throw new Error('Loaded game code does not match the reviewed native profile');",
            "} }",
        ]
    )


def _audit_462_extra_source(extra_source: str) -> str:
    allowed = set(_RVA_462.values()) | _GOVERNANCE_462_RVAS | _ALLOWED_LARGE_HEX
    seen_gov: set[int] = set()
    for match in _JS_TOKEN.finditer(extra_source):
        token = match.group(0)
        if not token.startswith(("0x", "0X")):
            continue
        val = int(token, 16)
        if val in _GOVERNANCE_462_RVAS:
            seen_gov.add(val)
        elif val > 0x150000 and val not in allowed:
            raise ValueError(f"Unmapped 4.6.2 RVA token in governance JS code: {token}")
    if seen_gov != _GOVERNANCE_462_RVAS:
        missing = sorted(hex(x) for x in _GOVERNANCE_462_RVAS - seen_gov)
        raise ValueError(f"Native 4.6.2 governance RVA inventory changed; missing: {missing}")
    return extra_source


def render_462_source(
    root: Path,
    source_names: Sequence[str],
    extra_names: Sequence[str] = (),
) -> str:
    """Render the full Corona Borealis v4.6.2 Frida JS agent with verified guards and RVAs."""
    assert not (set(_RVA_462) & _EXTRA_462_RVAS)
    assert not (set(_RVA_462.values()) & _GOVERNANCE_462_RVAS)
    raw = "\n".join((Path(root) / name).read_text(encoding="utf-8") for name in source_names)
    patched = _apply_462_transforms(raw)
    translated = _translate_462_rvas(patched)
    if extra_names:
        extra_raw = "\n".join((Path(root) / name).read_text(encoding="utf-8") for name in extra_names)
        audited = _audit_462_extra_source(extra_raw)
        return "\n".join([_signature_guard_462(), translated, audited])
    return "\n".join([_signature_guard_462(), translated])
