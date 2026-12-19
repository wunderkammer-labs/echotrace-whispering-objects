import re

COMPONENT = r"(0|[1-9][0-9]{0,5})"
RELEASE = re.compile(
    rf"{COMPONENT}\.{COMPONENT}\.{COMPONENT}(?:-(alpha|beta|rc)\.{COMPONENT})?"
)
LOOSE = re.compile(
    rf"{COMPONENT}(?:\.{COMPONENT})?(?:\.{COMPONENT})?(?:-(alpha|beta|rc)\.{COMPONENT})?"
)
STAGES = {"alpha": 0, "beta": 1, "rc": 2}
TAGS = {0: "a", 1: "b", 2: "rc"}


def key(text: str, *, loose: bool = False) -> tuple[int, ...]:
    pattern = LOOSE if loose else RELEASE
    match = pattern.fullmatch(text)
    if match is None:
        raise ValueError("The version is invalid.")
    major, minor, patch, stage, number = match.groups()
    parts = (int(major), int(minor or 0), int(patch or 0))
    if stage is None:
        return (*parts, 1)
    return (*parts, 0, STAGES[stage], int(number))


def normalised(text: str, *, loose: bool = False) -> str:
    match = (LOOSE if loose else RELEASE).fullmatch(text)
    if match is None:
        raise ValueError("The version is invalid.")
    major, minor, patch, stage, number = match.groups()
    base = f"{int(major)}.{int(minor or 0)}.{int(patch or 0)}"
    if stage is None:
        return base
    return f"{base}{TAGS[STAGES[stage]]}{int(number)}"
