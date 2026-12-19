from __future__ import annotations

import unicodedata

# Maximum note characters indexed into SQLite pinyin columns to avoid index bloat.
MAX_NOTE_CHARS = 512

# Verified run-length encoded syllable table for ALL 3,755 GB2312 level-1 Hanzi
# (zones 16..55, slots 1..94; zone 55 stops at slot 89), strictly ordered by GB2312.
# Uses 'v' for ü (e.g. lv, lve, nv, nve) to match standard Chinese keyboard input.
_GB2312_L1_SYLLABLES = (
    "a:2,ai:13,an:9,ang:3,ao:9,ba:18,bai:8,ban:15,bang:12,bao:17,bei:15,ben:4,"
    "beng:6,bi:24,bian:12,biao:4,bie:4,bin:6,bing:9,bo:19,bu:11,ca:1,cai:11,can:7,"
    "cang:5,cao:5,ce:5,ceng:2,cha:11,chai:3,chan:10,chang:13,chao:9,che:6,chen:10,"
    "cheng:15,chi:16,chong:5,chou:12,chu:16,chuai:1,chuan:7,chuang:6,chui:5,chun:7,"
    "chuo:2,ci:12,cong:6,cou:1,cu:4,cuan:3,cui:8,cun:3,cuo:6,da:6,dai:12,dan:15,"
    "dang:5,dao:12,de:3,deng:7,di:19,dian:16,diao:9,die:7,ding:9,diu:1,dong:10,"
    "dou:7,du:15,duan:6,dui:4,dun:9,duo:12,e:13,en:1,er:8,fa:8,fan:17,fang:11,"
    "fei:12,fen:15,feng:15,fo:1,fou:1,fu:45,ga:2,gai:6,gan:11,gang:9,gao:10,ge:17,"
    "gei:1,gen:2,geng:7,gong:15,gou:9,gu:18,gua:6,guai:3,guan:11,guang:3,gui:16,"
    "gun:3,guo:6,ha:1,hai:7,han:19,hang:3,hao:9,he:18,hei:2,hen:4,heng:5,hong:9,"
    "hou:7,hu:18,hua:9,huai:5,huan:14,huang:14,hui:21,hun:6,huo:10,ji:53,jia:17,"
    "jian:40,jiang:13,jiao:28,jie:27,jin:20,jing:25,jiong:2,jiu:17,ju:25,juan:7,"
    "jue:10,jun:11,ka:4,kai:5,kan:6,kang:7,kao:4,ke:15,ken:4,keng:2,kong:4,kou:4,"
    "ku:7,kua:5,kuai:4,kuan:2,kuang:8,kui:11,kun:4,kuo:4,la:7,lai:3,lan:15,lang:7,"
    "lao:9,le:2,lei:11,leng:3,li:34,lia:1,lian:14,liang:11,liao:13,lie:5,lin:11,"
    "ling:15,liu:11,long:9,lou:6,lu:20,lv:14,luan:6,lve:2,lun:7,luo:12,ma:9,mai:6,"
    "man:9,mang:6,mao:12,me:1,mei:16,men:3,meng:8,mi:14,mian:9,miao:8,mie:2,min:6,"
    "ming:6,miu:1,mo:17,mou:3,mu:15,na:7,nai:5,nan:3,nang:1,nao:5,ne:1,nei:2,nen:1,"
    "neng:1,ni:11,nian:7,niang:2,niao:2,nie:7,nin:1,ning:6,niu:4,nong:4,nu:3,nv:1,"
    "nuan:1,nve:2,nuo:4,o:1,ou:7,pa:6,pai:6,pan:8,pang:5,pao:7,pei:9,pen:2,peng:14,"
    "pi:17,pian:4,piao:4,pie:2,pin:5,ping:9,po:8,pou:1,pu:15,qi:36,qia:3,qian:22,"
    "qiang:8,qiao:15,qie:5,qin:11,qing:13,qiong:2,qiu:8,qu:13,quan:11,que:8,qun:2,"
    "ran:4,rang:5,rao:3,re:2,ren:10,reng:2,ri:1,rong:10,rou:3,ru:10,ruan:2,rui:3,"
    "run:2,ruo:2,sa:3,sai:4,san:4,sang:3,sao:4,se:3,sen:1,seng:1,sha:9,shai:2,"
    "shan:16,shang:8,shao:11,she:12,shen:16,sheng:11,shi:47,shou:10,shu:33,shua:2,"
    "shuai:4,shuan:2,shuang:3,shui:4,shun:4,shuo:4,si:16,song:8,sou:4,su:12,suan:3,"
    "sui:11,sun:3,suo:8,ta:9,tai:9,tan:18,tang:13,tao:11,te:1,teng:4,ti:15,tian:8,"
    "tiao:5,tie:3,ting:10,tong:13,tou:4,tu:11,tuan:2,tui:6,tun:3,tuo:11,wa:7,wai:2,"
    "wan:17,wang:10,wei:33,wen:10,weng:3,wo:9,wu:29,xi:35,xia:13,xian:26,xiang:20,"
    "xiao:18,xie:21,xin:10,xing:15,xiong:7,xiu:9,xu:19,xuan:10,xue:6,xun:14,ya:16,"
    "yan:33,yang:17,yao:15,ye:15,yi:53,yin:16,ying:18,yo:1,yong:15,you:20,yu:45,"
    "yuan:20,yue:10,yun:12,za:3,zai:7,zan:4,zang:3,zao:14,ze:5,zen:1,zeng:4,"
    "zha:14,zhai:6,zhan:17,zhang:15,zhao:10,zhe:10,zhen:16,zheng:15,zhi:43,"
    "zhong:11,zhou:14,zhu:26,zhua:2,zhuai:1,zhuan:6,zhuang:7,zhui:6,zhun:2,"
    "zhuo:11,zi:15,zong:7,zou:4,zu:8,zuan:2,zui:4,zun:2,zuo:8"
)

# High-frequency GB2312 level-2 / extension Simplified Chinese characters
# commonly found in filenames, projects, people/place names, tech & design terms.
_EXTRA_CHAR_GROUPS: dict[str, str] = {
    "ai": "霭",
    "an": "黯",
    "ao": "嗷",
    "ba": "钯",
    "bang": "浜",
    "bei": "呗",
    "bi": "璧哔篦",
    "bian": "汴",
    "bin": "缤",
    "bo": "钹礴",
    "can": "璨",
    "cha": "嚓",
    "chan": "禅潺",
    "chen": "宸",
    "cheng": "晟",
    "chi": "螭嗤",
    "chong": "憧",
    "chou": "俦",
    "chu": "褚",
    "chui": "槌",
    "cong": "琮淙",
    "cui": "璀",
    "da": "哒",
    "dai": "玳黛岱",
    "dang": "宕铛",
    "di": "嘀",
    "dong": "咚氡",
    "du": "牍嘟怼",
    "dui": "",
    "duo": "咄",
    "e": "婀呃",
    "en": "嗯",
    "fei": "绯霏翡",
    "fu": "芙",
    "gai": "丐",
    "gan": "苷",
    "gao": "缟",
    "ge": "舸嗝",
    "gen": "艮",
    "geng": "哽",
    "gou": "枸",
    "gu": "钴",
    "gua": "呱",
    "guan": "莞",
    "gui": "皈",
    "hai": "嗨",
    "han": "晗瀚菡焓",
    "hao": "昊皓薅",
    "he": "壑",
    "hu": "琥",
    "huan": "寰",
    "huang": "璜惚",
    "hui": "晖诙",
    "ji": "笄叽霁",
    "jia": "岬伽",
    "jiang": "绛",
    "jiao": "蛟皎",
    "jin": "瑾矜",
    "jing": "璟",
    "jiong": "囧",
    "jiu": "啾",
    "jue": "珏玦噘",
    "jun": "筠珺",
    "ka": "咔",
    "kai": "恺",
    "ke": "氪嗑",
    "kuang": "哐",
    "kun": "鲲",
    "kuo": "蛞",
    "lan": "岚",
    "lao": "崂铑",
    "lei": "嘞",
    "li": "锂莅",
    "liao": "缭",
    "lie": "冽咧",
    "lin": "嶙膦麟",
    "ling": "绫",
    "liu": "遛",
    "long": "胧",
    "lou": "喽",
    "lu": "璐鹭橹舻撸",
    "luo": "珞啰",
    "lv": "捋",
    "mao": "瑁",
    "mei": "魅",
    "meng": "朦",
    "miao": "淼喵缈",
    "min": "旻岷",
    "ming": "溟茗",
    "mu": "沐钼",
    "nao": "瑙",
    "niao": "袅",
    "nuo": "喏",
    "o": "噢",
    "peng": "嘭",
    "piao": "缥",
    "ping": "娉",
    "po": "珀",
    "pu": "璞",
    "qi": "琪琦淇绮麒",
    "qian": "芊",
    "qiao": "荞",
    "qing": "磬",
    "qiong": "穹",
    "qu": "岖",
    "quan": "荃",
    "rao": "娆",
    "rong": "嵘榕",
    "rui": "睿",
    "sa": "飒",
    "shan": "姗",
    "shang": "熵",
    "shen": "哂燊",
    "sheng": "笙",
    "shi": "弑",
    "shua": "唰",
    "song": "嵩",
    "sou": "嗖",
    "sun": "隼",
    "ta": "嗒",
    "tai": "肽钛",
    "tan": "忐",
    "tang": "傥",
    "tao": "啕",
    "ti": "倜",
    "tiao": "窕",
    "ting": "婷霆",
    "tong": "佟",
    "wei": "薇炜嵬",
    "wo": "喔",
    "wu": "妩唔",
    "xi": "皙曦嬉禧",
    "xia": "遐",
    "xian": "氙霰娴",
    "xiao": "箫绡骁",
    "xie": "榭澥",
    "xin": "鑫昕",
    "xiu": "岫溴咻",
    "xu": "煦",
    "xuan": "璇萱炫漩煊",
    "xue": "谑",
    "xun": "洵浔埙巽峋",
    "ya": "氩",
    "yan": "妍晏",
    "yao": "曜爻吆窈",
    "ye": "烨",
    "yi": "弈奕驿漪咦翊燚",
    "yin": "霪氤",
    "ying": "瀛莺璎瑛",
    "you": "黝",
    "yu": "昱瑜妤煜阈",
    "yuan": "媛鸢",
    "yue": "玥",
    "yun": "昀氲",
    "zan": "簪",
    "zang": "奘",
    "zha": "吒",
    "zhang": "璋",
    "zhe": "喆赭",
    "zhen": "榛",
    "zheng": "筝峥",
    "zhi": "酯栀",
    "zhu": "箸渚",
    "zhuo": "擢",
    "zi": "梓",
}

# Fix single-char polyphone placements: 怼 is 'dui' (not 'du').
_EXTRA_CHAR_GROUPS["du"] = "牍嘟"
_EXTRA_CHAR_GROUPS["dui"] = "怼"

# Override a few GB2312 default readings to match everyday Mandarin usage.
_POLYPHONE_DEFAULTS: dict[str, str] = {
    "还": "hai",
    "都": "dou",
    "着": "zhe",
}

# High-frequency office/dev/place polyphone phrases: phrase -> syllable tuple.
_PHRASE_OVERRIDES: dict[str, tuple[str, ...]] = {
    "音乐": ("yin", "yue"),
    "乐谱": ("yue", "pu"),
    "乐器": ("yue", "qi"),
    "乐队": ("yue", "dui"),
    "配乐": ("pei", "yue"),
    "银行": ("yin", "hang"),
    "行业": ("hang", "ye"),
    "行情": ("hang", "qing"),
    "排行": ("pai", "hang"),
    "航班": ("hang", "ban"),
    "重新": ("chong", "xin"),
    "重复": ("chong", "fu"),
    "重构": ("chong", "gou"),
    "重绘": ("chong", "hui"),
    "重叠": ("chong", "die"),
    "重置": ("chong", "zhi"),
    "重合": ("chong", "he"),
    "重载": ("chong", "zai"),
    "重命名": ("chong", "ming", "ming"),
    "会计": ("kuai", "ji"),
    "财会": ("cai", "kuai"),
    "大厦": ("da", "sha"),
    "调色": ("tiao", "se"),
    "调试": ("tiao", "shi"),
    "调整": ("tiao", "zheng"),
    "调节": ("tiao", "jie"),
    "调音": ("tiao", "yin"),
    "调休": ("tiao", "xiu"),
    "调参": ("tiao", "can"),
    "校对": ("jiao", "dui"),
    "校准": ("jiao", "zhun"),
    "校色": ("jiao", "se"),
    "校正": ("jiao", "zheng"),
    "校验": ("jiao", "yan"),
    "模板": ("mu", "ban"),
    "模具": ("mu", "ju"),
    "角色": ("jue", "se"),
    "西藏": ("xi", "zang"),
    "宝藏": ("bao", "zang"),
    "差旅": ("chai", "lv"),
    "出差": ("chu", "chai"),
    "朝阳": ("chao", "yang"),
    "朝向": ("chao", "xiang"),
    "传记": ("zhuan", "ji"),
    "归还": ("gui", "huan"),
    "还款": ("huan", "kuan"),
    "退还": ("tui", "huan"),
    "返还": ("fan", "huan"),
    "还原": ("huan", "yuan"),
    "成都": ("cheng", "du"),
    "首都": ("shou", "du"),
    "都市": ("du", "shi"),
    "都会": ("du", "hui"),
    "着色器": ("zhuo", "se", "qi"),
    "着色": ("zhuo", "se"),
    "着重": ("zhuo", "zhong"),
    "成长": ("cheng", "zhang"),
    "增长": ("zeng", "zhang"),
    "校长": ("xiao", "zhang"),
    "董事长": ("dong", "shi", "zhang"),
    "部长": ("bu", "zhang"),
    "局长": ("ju", "zhang"),
    "组长": ("zu", "zhang"),
    "院长": ("yuan", "zhang"),
    "馆长": ("guan", "zhang"),
    "处长": ("chu", "zhang"),
    "店长": ("dian", "zhang"),
    "了解": ("liao", "jie"),
    "打卡": ("da", "ka"),
    "显卡": ("xian", "ka"),
    "网卡": ("wang", "ka"),
    "音乐盒": ("yin", "yue", "he"),
    "秘鲁": ("bi", "lu"),
}


def _build_tables() -> tuple[dict[str, str], dict[str, tuple[tuple[str, tuple[str, ...]], ...]], int, int]:
    """Decode compact GB2312 level-1 table and merge extras into O(1) lookup maps."""
    l1_chars: list[str] = []
    for qu in range(16, 56):
        max_wei = 89 if qu == 55 else 94
        lead = qu + 0xA0
        for wei in range(1, max_wei + 1):
            l1_chars.append(bytes((lead, wei + 0xA0)).decode("gb2312"))

    pinyin_map: dict[str, str] = {}
    cursor = 0
    for item in _GB2312_L1_SYLLABLES.split(","):
        syllable, count_str = item.split(":")
        count = int(count_str)
        for ch in l1_chars[cursor : cursor + count]:
            pinyin_map[ch] = syllable
        cursor += count

    if cursor != len(l1_chars):  # pragma: no cover - build-time invariant
        raise RuntimeError(f"GB2312 table mismatch: decoded {cursor}, expected {len(l1_chars)}")

    level1_count = len(pinyin_map)

    extra_count = 0
    for syllable, chars in _EXTRA_CHAR_GROUPS.items():
        for ch in chars:
            if ch not in pinyin_map:
                pinyin_map[ch] = syllable
                extra_count += 1

    pinyin_map.update(_POLYPHONE_DEFAULTS)

    # Index phrases by first character, longest phrase first for greedy matching.
    by_starter: dict[str, list[tuple[str, tuple[str, ...]]]] = {}
    for phrase, syllables in _PHRASE_OVERRIDES.items():
        by_starter.setdefault(phrase[0], []).append((phrase, syllables))
    phrase_index = {
        ch: tuple(sorted(entries, key=lambda pair: len(pair[0]), reverse=True))
        for ch, entries in by_starter.items()
    }

    return pinyin_map, phrase_index, level1_count, extra_count


_PINYIN_MAP, _PHRASE_INDEX, LEVEL1_CHAR_COUNT, EXTRA_CHAR_COUNT = _build_tables()
CHAR_COUNT = len(_PINYIN_MAP)
PHRASE_COUNT = len(_PHRASE_OVERRIDES)


def _is_cjk_ideograph(code: int) -> bool:
    """Return True if Unicode code point is a CJK unified/extension ideograph."""
    return (
        0x4E00 <= code <= 0x9FFF
        or 0x3400 <= code <= 0x4DBF
        or 0xF900 <= code <= 0xFAFF
        or 0x20000 <= code <= 0x2CEAF
    )


def _convert(text: str, *, abbr: bool) -> str:
    """Convert text into compact lowercase full pinyin or initials."""
    if not text:
        return ""
    if not text.isascii():
        text = unicodedata.normalize("NFKC", text)

    out: list[str] = []
    append = out.append
    pinyin_get = _PINYIN_MAP.get
    phrase_get = _PHRASE_INDEX.get
    n = len(text)
    i = 0

    while i < n:
        ch = text[i]
        code = ord(ch)

        if code < 128:
            # Fast ASCII path: preserve lowercase letters/digits, drop separators/punctuation.
            if 97 <= code <= 122 or 48 <= code <= 57:
                append(ch)
            elif 65 <= code <= 90:
                append(chr(code + 32))
            i += 1
            continue

        # Check short polyphone phrase overrides only on starter characters.
        candidates = phrase_get(ch)
        if candidates is not None:
            matched = False
            for phrase, syllables in candidates:
                plen = len(phrase)
                if i + plen <= n and text.startswith(phrase, i):
                    if abbr:
                        for s in syllables:
                            append(s[0])
                    else:
                        out.extend(syllables)
                    i += plen
                    matched = True
                    break
            if matched:
                continue

        # O(1) dictionary lookup for 4,000+ covered Hanzi.
        syllable = pinyin_get(ch)
        if syllable is not None:
            append(syllable[0] if abbr else syllable)
            i += 1
            continue

        # Preserve unknown CJK ideographs verbatim so original text stays searchable.
        if _is_cjk_ideograph(code):
            append(ch)
        elif ch.isalnum():
            # Preserve other letters/digits (e.g. accented Latin, Kana, Hangul) in lowercase.
            append(ch.lower())
        # Everything else (punctuation, whitespace, symbols, emoji) is skipped.
        i += 1

    return "".join(out)


def to_pinyin_full(text: str) -> str:
    """Return a compact, lowercase full-pinyin string suitable for substring LIKE search.

    - Hanzi are converted to tone-free lowercase pinyin ('v' represents ü).
    - ASCII/alphanumeric words and digits are kept in lowercase.
    - Separators, punctuation, whitespace, and emoji are removed so cross-separator
      queries (e.g. ``"shixu"``, ``"xuanchuanpian"``, ``"shixufindex"``) all match.
    - Unmapped rare Hanzi are preserved verbatim.
    """
    return _convert(text, abbr=False)


def to_pinyin_abbr(text: str) -> str:
    """Return a compact, lowercase pinyin-initials string suitable for substring LIKE search.

    - Hanzi are converted to their pinyin initial letter.
    - Contiguous alphanumeric runs (e.g. ``"Findex"``, ``"16x9"``, ``"mp4"``) are preserved
      in full lowercase so both ``"sx"``, ``"xcp"``, ``"findex"``, and ``"sxfindex"`` match.
    - Separators, punctuation, whitespace, and emoji are removed.
    - Unmapped rare Hanzi are preserved verbatim.
    """
    return _convert(text, abbr=True)


def _split_rel_path_segments(rel_path: str, name: str) -> list[str]:
    """Split a relative path on '/' or '\\' and drop a trailing segment equal to name."""
    if not rel_path:
        return []
    parts = [seg for seg in rel_path.replace("\\", "/").split("/") if seg and seg != "."]
    if parts and name and parts[-1] == name:
        parts.pop()
    return parts


def build_search_pinyin(name: str, rel_path: str = "", note: str = "") -> tuple[str, str]:
    """Build ``(pinyin_full, pinyin_abbr)`` strings for SQLite indexing columns.

    Fields and directory segments are joined with a single space to avoid accidental
    cross-boundary matches while keeping each segment compact for substring LIKE queries.
    Notes longer than ``MAX_NOTE_CHARS`` are truncated to prevent index bloat.
    """
    full_parts: list[str] = []
    abbr_parts: list[str] = []

    def _add(segment: str) -> None:
        if not segment:
            return
        full_val = to_pinyin_full(segment)
        if full_val:
            full_parts.append(full_val)
            abbr_parts.append(to_pinyin_abbr(segment))

    _add(name)

    for seg in _split_rel_path_segments(rel_path, name):
        _add(seg)

    if note:
        _add(note[:MAX_NOTE_CHARS])

    return " ".join(full_parts), " ".join(abbr_parts)


def normalize_query_tokens(query: str) -> list[str]:
    """Split a search query on whitespace into NFKC-normalized lowercase tokens.

    Internal punctuation such as ``.``, ``-``, and ``_`` is preserved inside tokens so
    the same token list works for both raw filename LIKE matching (e.g. ``".mp4"``,
    ``"report.pdf"``) and pinyin column LIKE matching.
    """
    if not query:
        return []
    if not query.isascii():
        query = unicodedata.normalize("NFKC", query)
    return [tok for tok in query.lower().split() if tok]


def get_coverage_stats() -> dict[str, int]:
    """Return dictionary coverage metrics for diagnostics and tests."""
    return {
        "level1_chars": LEVEL1_CHAR_COUNT,
        "extra_chars": EXTRA_CHAR_COUNT,
        "total_chars": CHAR_COUNT,
        "phrase_overrides": PHRASE_COUNT,
    }


__all__ = [
    "CHAR_COUNT",
    "EXTRA_CHAR_COUNT",
    "LEVEL1_CHAR_COUNT",
    "MAX_NOTE_CHARS",
    "PHRASE_COUNT",
    "build_search_pinyin",
    "get_coverage_stats",
    "normalize_query_tokens",
    "to_pinyin_abbr",
    "to_pinyin_full",
]
