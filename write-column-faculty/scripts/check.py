#!/usr/bin/env python3
"""교수 칼럼 자동 점검.

사용법: python3 check.py 칼럼.txt [소식지|학보|신문] [짧은 판 목표 예: 1100-1440]

입력 파일 형식: 첫 줄 제목, 빈 줄, 본문 단락(빈 줄로 구분), 마지막 단락 필자 표기.
계산으로 확인하는 항목만 본다. 사실 대조와 주장 판단은 하지 않는다.
"""
import re
import sys

RANGES = {"소식지": (1500, 2000), "학보": (2000, 2500), "신문": (1800, 2200)}
STYLE = {"소식지": "합니다체", "학보": "합니다체", "신문": "한다체"}
# AI 흔적 후보 (references/anti-traces.md 2·3절). 후보이며, 인용·메모 표현은 사람이 걸러 낸다.
TRACE_PHRASES = {
    "판단 미루기": r"라고 할 수 있|인 것으로 보인|에 다름 아니",
    "공허한 술어": r"중요한 역할|빼놓을 수 없|의 핵심은",
    "빈 수식": r"다양한|효율적으로|급변하는|나날이 발전|4차 산업혁명",
    "연결 남용": r"을 통해|를 통해|를 통하여|을 통하여",
    "요약 반복": r"결론적으로|정리하자면|요컨대",
    "촉구형 끝": r"(할|볼|맡을|셀|설) 때(다|입니다)\.|할 시점(이다|입니다)\.",
    "형식명사 결산": r"다는 뜻이|다는 것이다|다는 것입니다|라는 점이|셈이다|셈입니다",
    "의미 부여": r"주목할 만|의미가 크|시사점|새로운 장을|가능성을 보여",
    "불필요한 연결어": r"이러한 측면에서|전반적으로 볼 때|일반적으로 말하면|더 나아가|이를 통해|이와 같이|뿐만 아니라",
    "양비 완곡": r"양쪽 모두|장점도 있지만|신중하게 접근|균형 잡힌",
    "챗봇 말투": r"좋은 질문|정리해 드리겠|살펴보겠습니다|말씀드리면",
    "명령형": r"(하|보|가|오|주|드|쓰|적|읽)십시오",
}
STRUCT_LIMITS = {  # 이름: (패턴, 한 글 허용 횟수)
    "물론~그럼에도": (r"물론.{0,200}그럼에도", 1),
    "문제는": (r"(^|\n)문제는|\. 문제는", 1),
    "첫째·둘째·셋째": (r"첫째[,.]?\s", 1),
    "정형 대구(시작하고~판가름)": (r"시작하고.{0,30}판가름", 0),
    "A가 아니라 B": (r"아니라", 2),
}

# 고정 틀 표지: 한 글에 셋 이상 함께 쓰면, 같은 스킬로 쓴 글이 모두 같은 틀로 보인다
TEMPLATE_MARKERS = {
    "물론~그럼에도": r"물론[^.]*\.[^.]*그럼에도|물론.{0,200}그럼에도",
    "문제는": r"문제는",
    "첫째·둘째·셋째": r"첫째",
    "셈이다/셈입니다": r"셈(이다|입니다)",
    "촉구형 끝(~할 때다)": r"때(다|입니다)\.\s*$",
    "정형 대구": r"시작하고.{0,30}(판가름|끝난)",
}

BANNED = ["압도적인", "최고의", "놀라운", "엄청", "대폭", "혁신적인", "획기적인",
          "완벽한", "매우", "정말", "너무", "진짜", "완전", "쉽게", "빠르게",
          "것 같습니다", "것 같다"]


def strip_quotes(s):
    """따옴표 안 인용과 괄호 출처는 문체·길이 판정에서 뺀다."""
    s = re.sub(r"[\"“][^\"”]*[\"”]", "", s)
    s = re.sub(r"['‘][^'’]*['’]", "", s)
    return re.sub(r"\([^)]*\)", "", s)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    text = open(sys.argv[1], encoding="utf-8").read().strip()
    venue = sys.argv[2] if len(sys.argv) > 2 else None
    short = None  # 짧은 판 목표: 세 번째 인자 "최소-최대" (예: 1100-1440)
    if len(sys.argv) > 3 and "-" in sys.argv[3]:
        a, b = sys.argv[3].split("-")
        short = (int(a), int(b))
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    title, body_paras = paras[0], paras[1:]
    # 끝의 필자 표기와 '개인 의견' 문구는 본문에서 뺀다
    tail = []
    def is_tail(p):
        if "개인의 의견" in p or "개인 의견" in p:
            return True
        # 필자 표기: 60자 미만, 문장부호로 끝나지 않고, '·'나 '교수'가 있다
        return len(p) < 60 and not re.search(r"[.?!]$", p) and ("·" in p or "교수" in p)
    while body_paras and is_tail(body_paras[-1]):
        tail.insert(0, body_paras.pop())
    byline = " / ".join(t.replace("\n", " ") for t in tail)
    body = "\n".join(body_paras)
    chars = len(body.replace("\n", ""))
    sents = [s.strip() for s in re.split(r"(?<=[.?!])\s+|\n", body) if s.strip()]
    long_sents = [(len(strip_quotes(s)), s) for s in sents if len(strip_quotes(s)) > 60]
    plain = strip_quotes(body)
    hamnida = len(re.findall(r"(?<!아)니다[.?!]", plain))
    handa = len(re.findall(r"(?<!니)다[.?!]", plain)) + len(re.findall(r"아니다[.?!]", plain))
    banned = [w for w in BANNED if w in text]
    seen, repeats = set(), []
    for s in sents:
        key = re.sub(r"\s", "", s)
        if key in seen and len(key) > 10:
            repeats.append(s)
        seen.add(key)
    semta = len(re.findall(r"셈(이다|입니다)", body))
    possible = len(re.findall(r"[가-힣]+ 수 있(다|습니다)", body))

    print(f"제목: {title}")
    print(f"필자 표기: {byline or '없음'}")
    print(f"본문 글자 수(공백 포함): {chars}")
    if short:
        lo, hi = short
        state = "범위 안" if lo <= chars <= hi else (f"{lo - chars}자 모자람" if chars < lo else f"{chars - hi}자 넘음")
        print(f"짧은 판 목표 {lo:,}~{hi:,}자: {state}")
    if venue in RANGES:
        lo, hi = RANGES[venue]
        state = "범위 안" if lo <= chars <= hi else (f"{lo - chars}자 모자람" if chars < lo else f"{chars - hi}자 넘음")
        print(f"분량 기준 {lo:,}~{hi:,}자: {state}")
    print(f"단락 수: {len(body_paras)} | 문장 수: {len(sents)} | 평균 문장 길이: {chars // max(len(sents), 1)}자")
    print(f"60자 초과 문장: {len(long_sents)}")
    for n, s in long_sents:
        print(f"  - {n}자: {s}")
    print(f"쓰지 않는 표현: {banned or '0건'}")
    style_note = f"합니다체 종결 {hamnida} / 한다체 종결 {handa}"
    if venue in STYLE:
        style_note += f" (기준: {STYLE[venue]})"
    print(f"문체(참고값): {style_note}")
    print(f"같은 문장 반복: {repeats or '0건'}")
    print(f"'셈이다/셈입니다' 횟수: {semta} (1회 이하 권장)")
    print(f"'~할 수 있다/있습니다' 횟수: {possible} (가능·허용 뜻인지 읽고 확인)")

    # AI 흔적 후보와 지수
    found, total = [], 0
    duty = len(re.findall(r"해야 한다|해야 합니다|할 필요가 있", plain))
    if duty > 2:  # 당위형은 한 글에 두 번까지 허용(anti-traces.md 2절)
        found.append(f"당위형 {duty}회(허용 2)")
        total += duty - 2
    for name, pat in TRACE_PHRASES.items():
        n = len(re.findall(pat, plain))
        if n:
            found.append(f"{name} {n}")
            total += n
    over = []
    for name, (pat, limit) in STRUCT_LIMITS.items():
        n = len(re.findall(pat, body))
        if n > limit:
            over.append(f"{name} {n}회(허용 {limit})")
            total += n - limit
    para_starts = [re.split(r"\s", p.strip())[0] for p in body_paras]
    dup_starts = {w for w in para_starts if para_starts.count(w) > 1 and w in ("그러나", "하지만", "물론", "그래서", "또한", "따라서")}
    if dup_starts:
        over.append(f"같은 단락 첫말 반복: {', '.join(dup_starts)}")
        total += len(dup_starts)
    markers = [name for name, pat in TEMPLATE_MARKERS.items() if re.search(pat, body, flags=re.S)]
    if len(markers) >= 3:
        over.append(f"고정 틀 표지 {len(markers)}개({', '.join(markers)}) — 셋 이상이면 틀 글로 보임")
        total += len(markers) - 2
    index = total * 1000 / max(chars, 1)
    grade = "낮음" if index <= 3 else ("보통" if index <= 8 else "높음")
    print(f"AI 흔적 표현 후보: {', '.join(found) or '0건'}")
    print(f"구조 반복 초과: {', '.join(over) or '0건'}")
    print(f"AI 흔적 지수(후보 기준): {index:.1f} / 1,000자 ({grade}) — 인용·메모 표현을 빼고 최종 판정")


if __name__ == "__main__":
    main()
